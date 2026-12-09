import pytest

from uktest.application import Application
from uktest.platform import QemuAarch64, XenHyperlaunch

APP = Application.simple(
    defconfig=[
        "CONFIG_LIBUKCONSOLE=y",
        "CONFIG_LIBUKSCHEDCOOP=n",
        "CONFIG_LIBUKBOOT_INITSCHEDRMS=y",
    ],
    source_code="""
    #include <stdio.h>
    int main(int argc, char **argv)
    {
        printf("=== DONE ===\\n");
        return 0;
    }
    """,
)


@pytest.mark.parametrize(
    "platform",
    [
        QemuAarch64(),
        XenHyperlaunch(defconfig=["CONFIG_LIBXENEMGCONS=y"]),
    ],
    ids=["kvm", "xen"],
)
def test_schedrms(platform):
    with platform.run(image=platform.build(APP)) as machine:
        machine.console.expect("=== DONE ===")
