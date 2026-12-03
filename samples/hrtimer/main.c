#include <unistd.h>
#include <uk/hrtimer.h>
#include <uk/print.h>
#include <uk/plat/time.h>

#define TIMER_PERIOD 50000000  /* 50ms */

static bool main_is_sleeping;

static struct uk_hrtimer timer;

static inline void resched(unsigned long delay)
{
    if (timer.expires == __NSEC_MAX) {
        timer.expires = ukplat_monotonic_clock();
    }
    timer.expires += delay;

    if (uk_hrtimer_start(&timer)) {
        uk_pr_err("Unable to start timer");
    }
}

void callback(void *priv)
{
    int *counter = (int *) priv;

    (*counter)--;

    uk_pr_info(">>> CALLBACK INVOKED (%d - %lu) main is %s <<<\n",
               *counter, timer.expires, main_is_sleeping ? "sleeping" : "running");

    if (*counter > 0) {
        resched(TIMER_PERIOD);
    }
}

int main(int argc, char **argv)
{
    (void) argc;
    (void) argv;

    volatile int counter = 40;

    unsigned long start = ukplat_monotonic_clock();
    uk_hrtimer_init(&timer, callback, &counter);

    resched(TIMER_PERIOD);

    main_is_sleeping = true;
    sleep(1);
    main_is_sleeping = false;

    while (counter);

    unsigned long end = ukplat_monotonic_clock();

    uk_pr_info("hrtimer done in %dms\n", (end - start) / 1000000);
    return 0;
}
