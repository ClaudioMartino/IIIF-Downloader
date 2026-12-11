# Exponential backoff

Binary [exponential backoff](https://en.wikipedia.org/wiki/Exponential_backoff) for retrying failed downloads was added in commit [db9e6c2](https://github.com/ClaudioMartino/IIIF-Downloader/commit/db9e6c29c05289b006df047d074786071a288f59). The time slot is set to 10 s and the contention window $`CW = \{1, \cdots, 2^{retry + 1}\}`$, where $`retry = 1, \cdots, retry\ max`$, hence the minimum contention window size ($`CW_{min}`$) used for the first retry is 4 (and $`CW = \{1, 2, 3, 4\}`$), and the maximum ($`CW_{max}`$) is $`2^{retry\ max + 1}`$.

The plots below show the performance results obtained by connecting to a server able to sustain less than 16 threads at a time. Above this limit, the server returned HTTP 429 responses and requests failed with read timeouts. Each experiment was repeated several times, and the plots report the averages. For each configuration, the percentage of downloaded pages was measured and, only for the runs in which the document was downloaded completely, the total download time was computed and normalized by the reference time (the time measured with less than 16 threads). 

![Performance when time slot = 10 s](backoff_10s.svg)

As can be seen, the best option is always to use fewer threads, so that no retries are needed. However, when this is not possible, the retry mechanism allows the whole document to be downloaded without errors.

One may consider reducing the time slot. The slot numbers are drawn from a discrete uniform distribution $`U\{1, 2^{retry + 1}\}`$, hence the expected delay is:

```math
E[delay] = E[slot] \times time\ slot = \frac{1 + 2^{retry + 1}}{2} \times time\ slot \approx 2^{retry} \times time\ slot
```

The expected delay with a 10 s time slot at retry k is essentially the same as the one obtained with a 5 s time slot at retry k + 1.

The results in terms of percentage of downloaded pages reflect this, as can be seen in the following plot obtained using a 5 s time slot. However, if an extra retry is needed, the overall download time increases, because additional time is spent establishing the connection and waiting for the server's response, particularly in the event of a timeout. 

![Performance when time slot = 5 s](backoff_5s.svg)

> [!NOTE]
> You can use [this script](/tools/plot_backoff.py) to draw the bar plots ([matplotlib](https://matplotlib.org) is needed).
