# pyuktest

pyuktest is an experimental runtime-testing infrastructure for Unikraft and Xen.

It builds a Unikraft application for a given platform, boots it in QEMU
(directly, or as a Xen domain) and gives you its console (a
[pexpect](https://pexpect.readthedocs.io/) object) to check its output. While
the machine runs, tests can also read and write its physical memory, and read
the Unikraft tracepoints it recorded. It is particularly useful with
[pytest](https://pytest.org/).

## Platforms

| Platform         | What runs                                                                  |
|------------------|----------------------------------------------------------------------------|
| `QemuAarch64`    | One Unikraft image booted directly by QEMU on arm64 (KVM platform)         |
| `XenHyperlaunch` | Xen on arm64: Unikraft domUs started at boot (dom0less), optionally a dom0 |

## Configuration

Platforms take their settings as keyword arguments, falling back to these
environment variables:

| Variable           | Meaning                                                   |
|--------------------|-----------------------------------------------------------|
| `UK_ROOT`          | Unikraft source tree (required)                           |
| `XEN_IMAGE`        | Xen hypervisor binary (required for `XenHyperlaunch`)     |
| `UK_LIBS`          | Directory where external libraries are looked up by name  |
| `CROSS_COMPILE`    | Toolchain prefix, guessed when cross-compiling if not set |
| `UKTEST_BUILD_DIR` | Where builds are cached (default: `uktest_cache`)         |

(Note: thanks to pytest-dotenv, these variables can be set locally in a .env file)

Platforms also take a `defconfig` list of Kconfig lines, added to every
application they build, e.g. `XenHyperlaunch(defconfig=["CONFIG_LIBXENEMGCONS=y"])`.
Other notable settings are:

| Platform         | Settings                                                                    |
|------------------|-----------------------------------------------------------------------------|
| all              | `build_dir`, `unikraft`, `libs_dir`, `cross_compile`, `jobs`, `qemu`, `cpu_model`, `memory_mb`, `cpus` |
| `QemuAarch64`    | `bootargs`                                                                  |
| `XenHyperlaunch` | `xen`, `xen_bootargs`, `domu_memory_mb`, `domu_cpus`, `domu_bootargs`, `dom0_memory_mb`, `dom0_bootargs`, `dts_fragment` |

## Image

An `Image` is one or several related binaries that correspond to a bootable system.
It consists of:

* A kernel (a bootable binary) **required**
* An *optional* rootfs
* An *optional* device tree blob
* An *optional* debug-enabled ELF file of the kernel (used for debugging purposes)

`platform.build(app)` returns an `Image`, but one can also be created directly
from existing binaries, to boot something that pyuktest does not build, such as
another unikernel:

```python
from pathlib import Path
from uktest.image import Image

zephyr = Image(kernel=Path("path/to/zephyr/zephyr.bin"))
with XenHyperlaunch().run(domus=[zephyr]) as machine:
    machine.console.expect(r"\*\*\* Booting Zephyr OS")
```

## Applications

An `Application` represents a configured Unikraft application: its source
directory (the one with `Makefile.uk`), Kconfig lines (`defconfig`) and
external libraries (`libs`, either paths or names looked up in `UK_LIBS`).

`Application.from_dir(path)` uses an existing application directory, and reads
the `defconfig` file in `path`, if there is one.

`Application.simple(source_code, defconfig=..., libs=...)` creates an
application made of a single C file given inline, which is handy for small
tests. Its directory is generated in `<UKTEST_BUILD_DIR>/src/`, named after the
source code:

```python
HELLO_WORLD = Application.simple(
    defconfig=["CONFIG_LIBUKCONSOLE=y"],
    source_code="""
    #include <stdio.h>
    int main(int argc, char **argv)
    {
        printf("Hello Unikraft world!\\n");
        return 0;
    }
    """,
)
```

(Note: in a Python string, write `\\n` for C's `\n`, or use a raw string.)

`with_extra()` returns a copy with more Kconfig lines or libraries, so one
application can be built in several configurations:

```python
from uktest.application import Application

HELLO_WORLD = Application.from_dir("samples/helloworld")
app = HELLO_WORLD.with_extra(defconfig=["CONFIG_LIBPL011=y"])
```

`platform.build(app)` builds it and returns an `Image`. Each configuration
gets its own build directory, so rebuilding one is incremental.

## Example usage

### QEMU

```python
from uktest.application import Application
from uktest.platform import QemuAarch64

platform = QemuAarch64()
application = Application.from_dir("samples/helloworld")
image = platform.build(application)

with platform.run(image=image) as machine:
    machine.console.expect("Hello Unikraft world!")
```

`machine.console` waits at most `console_timeout` seconds (2.5 by default, an
argument of `run()`) for each `expect()`.

### Xen dom0less

Each image in `domus` is started by Xen as its own domain, with a vpl011
console whose output Xen prints on its own console. `run()` only hands over the
machine once Xen reports that it is loading every domain; otherwise it raises
`BootFailed`:

```python
from uktest.platform import XenHyperlaunch

platform = XenHyperlaunch()
image = platform.build(application.with_extra(defconfig=["CONFIG_LIBPL011=y"]))

# Run the image twice in 2 domUs, we should see the message twice
with platform.run(domus=[image, image]) as machine:
    machine.console.expect("Hello Unikraft world!")
    machine.console.expect("Hello Unikraft world!")
```

`platform.run(image=image)` is a shortcut for a single domU, so that the same
test can run on both `QemuAarch64` and `XenHyperlaunch`.

### Xen with a Linux dom0

A dom0 can be booted alongside the domUs. `Image.linux_from_dir()` loads a
Linux kernel (`Image`) and initramfs (`rootfs.cpio.gz`) from a directory, such as
a Buildroot output. The domUs and dom0 boot in parallel, so their messages can
show up in any order:

```python
from uktest.image import Image

linux = Image.linux_from_dir("path/to/buildroot/images/")

with platform.run(dom0=linux, domus=[image], console_timeout=15) as machine:
    boot_messages = ["Hello Unikraft world!", r"Booting Linux on physical CPU"]
    while boot_messages:
        found = machine.console.expect(boot_messages)
        boot_messages.pop(found)
```

Xen generates dom0's device tree itself, so the dom0 image must not have a
`dtb`. The dom0 memory and kernel command line are set with the
`dom0_memory_mb` and `dom0_bootargs` arguments of `XenHyperlaunch`.

### Patching Xen's device tree

`XenHyperlaunch(dts_fragment=...)` takes extra device tree source, applied on
top of the generated one. The domU nodes are labelled `domU1`, `domU2`, ... in
the order of `domus`, so a fragment can extend them, e.g. to give the first
domU a static shared memory region (host physical address `0x40000000`, mapped
at `0x80000000` in the guest):

```python
platform = XenHyperlaunch(
    dts_fragment="""
    &domU1 {
        shared-mem@40000000 {
            compatible = "xen,domain-shared-memory-v1";
            role = "owner";
            xen,shm-id = "shm";
            xen,shared-mem = /bits/ 64 <0x40000000 0x80000000 0x200000>;
        };
    };
"""
)
```

### Accessing the guest memory

`machine.memory` gives read/write access to the physical RAM of the running
machine, indexed by physical address. This can be used, for example, to write
into a shared memory region while the domains are running:

```python
with platform.run(domus=[image]) as machine:
    machine.memory.strcpy(0x40000000, "Hello from pytest!")
    data = machine.memory[0x40000000:0x40000012]
```

`memcpy(addr, data)` writes bytes, and single addresses read or write one byte.
See [samples/test_shmem.py](samples/test_shmem.py) for a complete test sharing
memory between a domU and pytest.

`machine.device_tree` returns the device tree the machine boots with, as
device tree source (for Xen: the host one, with the generated `/chosen` node).

### Tracepoints

For an image built with `CONFIG_LIBUKDEBUG_TRACEPOINTS=y`,
`machine.tracepoints[image]` reads its trace buffer from the machine memory and
returns an iterator over the recorded samples. They are parsed with Unikraft's own parser
(`support/scripts/uk_trace/parse.py` in `UK_ROOT`), from the image debug ELF.

Each sample is the parser's own dataclass (`tp_sample`), typed in pyuktest by
the `uktest.trace.TracepointSample` protocol:

| Attribute        | Meaning                                                    |
|------------------|------------------------------------------------------------|
| `tp.name`        | Name of the tracepoint (its definition is `tp`)            |
| `time`           | Timestamp of the sample, in nanoseconds                    |
| `args`           | Values of the arguments (`int` or `str`)                   |
| `formatted_args` | Arguments formatted with the tracepoint format string      |

On Xen, domUs get static memory (`xen,static-mem`), right after the modules in
host RAM, so that their memory can be found from the host.

```python
with platform.run(image=image) as machine:
    machine.console.expect("Tracepoint application done !")
    samples = [(t.tp.name, tuple(t.args)) for t in machine.tracepoints[image]]
    assert samples == [("my_tracepoint", (i,)) for i in range(3)]
```

See [samples/test_tracepoint.py](samples/test_tracepoint.py).

### Device passthrough

`platform.build(app, dts=...)` compiles the given device tree source into the
image `dtb`. For a Xen domU, it is the domain's passthrough device tree.

QEMU runs with a second PL011 at `0x9040000` (Xen keeps the first one), and
both are multiplexed on the console. A domU given this PL011 through its
passthrough device tree sees 2 UARTs: its vpl011 console and the real one. See
`test_hello_world_xen_only_one_pl011` in
[samples/test_console.py](samples/test_console.py).

## Samples

The [samples](samples) directory contains Unikraft applications and the tests
using them. Run them from the repository root with:

```sh
uv run pytest samples/
```

Some tests need files that are not in this repository (a Linux dom0 image) at
hard-coded paths: adapt them, or deselect them with `-k`.

| Test file                                        | What it covers                                                   |
|--------------------------------------------------|------------------------------------------------------------------|
| [test_console.py](samples/test_console.py)       | Inline hello world on QEMU, Xen dom0less, Linux dom0, passthrough |
| [test_shmem.py](samples/test_shmem.py)           | Xen static shared memory, written to by pytest, sealed or not    |
| [test_tracepoint.py](samples/test_tracepoint.py) | Reading tracepoints, on QEMU and Xen                             |
| [test_hrtimer.py](samples/test_hrtimer.py)       | High-resolution timer callbacks in a Xen domU                    |
