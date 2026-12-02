#include <unistd.h>
#include <uk/hrtimer.h>
#include <uk/print.h>
#include <uk/plat/time.h>

/* nolibc does not declare usleep(); it is provided by posix-time */
int usleep(useconds_t usec);

static struct uk_hrtimer timer;

#define NSEC (1)
#define USEC (1000 * NSEC)
#define MSEC (1000 * USEC)
#define SEC  (1000 * MSEC)

static inline void resched(unsigned long delay)
{
    timer.expires += delay;

    if (uk_hrtimer_start(&timer)) {
        uk_pr_err("Unable to start timer");
    }
}

int callback(void *priv)
{
    (void) priv;
    static int count;

    count++;
    uk_pr_info(">>> CALLBACK INVOKED (%d - %lu) <<<\n", count, timer.expires);

    if (count <= 18) {
        resched(50 * MSEC);
    }

    return 0;
}

int main(int argc, char **argv)
{
    (void) argc;
    (void) argv;

    unsigned long start = ukplat_monotonic_clock();
    uk_hrtimer_init(&timer, callback, NULL);
    timer.expires = start;
    resched(100 * MSEC);

    sleep(2);

    unsigned long end = ukplat_monotonic_clock();
    uk_pr_info("hrtimer done in %dms\n", (end - start) / 1000000);
    return 0;
}
