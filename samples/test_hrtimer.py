from uktest.application import Application
from uktest.platform import XenHyperlaunch


def test_highres_timer():
    platform = XenHyperlaunch()
    image = platform.build(Application.from_dir("samples/hrtimer"))

    last_ts = None
    with platform.run(image=image) as machine:
        # Wait for application to complete
        for i in range(40):
            machine.console.expect(
                r"\[\s*(?P<sys_ts>\d+\.\d+)\][^\n]+"
                rf">>> CALLBACK INVOKED \({40 - i - 1} - (?P<ts>\d+)\) "
                r"main is (?P<main>running|sleeping) <<<"
            )

            m = machine.console.match
            assert m is not None
            ts = int(m["ts"])

            if i < 20:
                assert m["main"] == "sleeping"
            elif i > 20:
                assert m["main"] == "running"

            if last_ts is not None:
                dt = ts - last_ts
                assert dt == 50e6
            last_ts = ts

        machine.console.expect("hrtimer done")
