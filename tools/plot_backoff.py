import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
from matplotlib.patches import Patch
import csv
from math import ceil

# Constants
csv_file = "docs/data_backoff.csv"
colors = ["gray", "blue", "orange", "green", "red", "purple"]
colors = ["tab:" + c for c in colors]
bar_width = 0.1

# Create x values lists from csv (unique values)
threads = []
time_slots = []
retries_max = []
with open(csv_file, "r") as data:
    dictionary = csv.DictReader(data)
    for line in dictionary:
        if int(line["time slot"]) not in time_slots:
            time_slots.append(int(line["time slot"]))
        if int(line["threads"]) not in threads:
            threads.append(int(line["threads"]))
        if int(line["retries"]) not in retries_max:
            retries_max.append(int(line["retries"]))

# Create labels from threads list
lower_limit = 15
labels = [str(t) + " threads" if t > lower_limit else "1 to " + str(t) + " threads" for t in threads]

# Create y values structure from csv: threads -> time slot -> y (rate, time)
th_ts_success_time = []
for t in threads:
    ts_success_time = []
    for ts in time_slots:
        success_time = []
        with open(csv_file, "r") as data:
            dictionary = csv.DictReader(data)
            success_time = [[int(x["success"]), int(x["time"])] for x in dictionary if x["threads"] == str(t) and x["time slot"] == str(ts)]
        ts_success_time.append(success_time)
    th_ts_success_time.append(ts_success_time)

# Loop over time slots
bar_y_lim = 0
for i_ts, ts in enumerate(time_slots):
    fig = plt.figure(i_ts + 1)

    # Loop over threads
    ref = []
    for i_th, th in enumerate(threads):
        # Read values (rate, time)
        success_time = th_ts_success_time[i_th][i_ts]
        rates = [x[0] for x in success_time]
        times = [x[1] if x[0] == 100 else 0 for x in success_time]  # remove times if rate is not 100%

        # Compute relative times
        if i_th == 0:
            ref = times
        times = [t / r for t, r in zip(times, ref)]

        # Get upper limit for time subplot
        bar_y_lim = max(bar_y_lim, max(times))

        # Add values to 2 subplots (bars after the first shifter)
        plt.subplot(211)
        ax = plt.gca()
        ax.bar([x + i_th*bar_width for x in retries_max], rates, width=bar_width, label=labels[i_th], color=colors[i_th])

        plt.subplot(212)
        ax = plt.gca()
        ax.bar([x + i_th*bar_width for x in retries_max], times, width=bar_width, label=labels[i_th], color=colors[i_th])

        # Add axes labels
        plt.subplot(211)
        ax = plt.gca()
        ax.set_ylabel("Downloaded pages")

        plt.subplot(212)
        ax = plt.gca()
        ax.set_xlabel("Max retries")
        ax.set_ylabel("Relative download time (100% only)")

        # Set axis ticks
        plt.subplot(211)
        ax = plt.gca()
        ax.xaxis.set_major_locator(mtick.MultipleLocator(1))
        tick_shift = (len(threads) - 1) / 2 * bar_width
        shifted_retries_max = [x + tick_shift for x in retries_max]
        ax.set_xticks(shifted_retries_max, retries_max)
        ax.yaxis.set_major_formatter(mtick.PercentFormatter())

        plt.subplot(212)
        ax = plt.gca()
        ax.set_xticks(shifted_retries_max, retries_max)

        # Add grids
        plt.subplot(211)
        ax = plt.gca()
        ax.grid(axis="y", linestyle="--", linewidth=0.5)
        ax.set_axisbelow(True)

        plt.subplot(212)
        ax = plt.gca()
        ax.grid(axis="y", linestyle="--", linewidth=0.5)
        ax.set_axisbelow(True)

    fig.suptitle("time slot = " + str(ts) + " s")

    # Add legend
    handles = [Patch(color=c, label=l) for c, l in zip(colors, labels)]
    fig.legend(handles=handles, loc="lower center", ncol=5)

# Set y axis of time plots
bar_y_lim = ceil(bar_y_lim)
for i_ts, ts in enumerate(time_slots):
    plt.figure(i_ts + 1)
    plt.subplot(212)
    ax = plt.gca()
    ax.set_ylim(0, bar_y_lim)
    ax.set_yticks(range(bar_y_lim + 1))

# Show final plots
plt.show()
