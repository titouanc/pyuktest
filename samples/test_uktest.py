import pytest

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
