import pytest
from pexpect import TIMEOUT

from uktest.application import Application
from uktest.platform import QemuAarch64, XenHyperlaunch

APP = Application.simple(
    defconfig=[
        "CONFIG_LIBUKCONSOLE=y",
        "CONFIG_LIBUKPRINT_LOGBUF=y",
        "CONFIG_LIBUKPRINT_TEST=y",
        "CONFIG_LIBUKTEST=y",
        "CONFIG_LIBUKTEST_ALL=y",
        "CONFIG_LIBUKTEST_FAILFAST=y",
        "CONFIG_ARM64_FEAT_LSE=y",
    ],
    source_code="""
    #include <stdio.h>
    int main(int argc, char **argv)
    {
        printf("=== ALL TESTS PASSED ===\\n");
        return 0;
    }
    """,
)


@pytest.mark.parametrize(
    "platform",
    [
        QemuAarch64(defconfig=["CONFIG_LIBUKRANDOM=y"]),
        XenHyperlaunch(defconfig=["CONFIG_LIBXENEMGCONS=y"]),
    ],
    ids=["kvm", "xen"],
)
def test_uktest(platform):
    with platform.run(image=platform.build(APP)) as machine:
        EXPECTED = [
            "=== ALL TESTS PASSED ===",
            r"(expected `[^`]+` to be [^\.]+) \.* ?\[ FAILED \]",
            r"CRIT: (.+) Assertion failure: (.+)\n",
        ]
        while (r := machine.console.expect(EXPECTED)) > 0:
            match r:
                case 1:
                    raise AssertionError(machine.console.match[1].rstrip(" ."))
                case 2:
                    m = machine.console.match
                    raise AssertionError(f"{m[2].strip()} ({m[1].strip()})")


# Cortex A-53 does not have Armv8.1 Large System Extensions
CPU_NO_LSE = "cortex-a53"


def test_no_lse_kvm():
    platform = QemuAarch64(cpu_model=CPU_NO_LSE)
    with platform.run(image=platform.build(APP)) as machine:
        # QEMU won't print any output (see plat/kvm/arm/entry64.S)
        machine.console.expect(TIMEOUT)


def test_no_lse_xen():
    platform = XenHyperlaunch(defconfig=["CONFIG_LIBXENEMGCONS=y"], cpu_model=CPU_NO_LSE)
    with platform.run(image=platform.build(APP)) as machine:
        # Xen already has a functioning console so we get an error message
        # (see plat/xen/arm/entry64.S)
        machine.console.expect("Unsupported CPU, FEAT_LSE is missing")
