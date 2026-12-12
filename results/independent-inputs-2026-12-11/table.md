| job | pool | node | work | idle | start_exit | wait | sd_wall | max_mean | sd_work | work0 | cpu |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 63035079 | 1_same_1024 | 83.46 | 80.04 | 0.67 | 2.07 | 0.66 | 0.50 | 0.78 | 0.46 | 1280.88 | 20.393 |
| 63035079 | 2_indep_1024 | 83.80 | 79.76 | 0.61 | 2.08 | 1.35 | 1.00 | 1.62 | 1.03 | 1277.28 | 20.340 |
| 63035080 | 1_indep_1024 | 83.79 | 79.36 | 0.59 | 2.06 | 1.78 | 1.44 | 2.15 | 1.46 | 1277.99 | 20.235 |
| 63035080 | 2_same_1024 | 83.43 | 79.55 | 0.67 | 2.04 | 1.18 | 1.02 | 1.41 | 1.04 | 1284.98 | 20.277 |

63035079: indep - same: node +0.35, work -0.28, idle -0.07, start and exit +0.01, wait +0.69 node-ms per event; work of process 0 -3.60
63035080: indep - same: node +0.35, work -0.20, idle -0.08, start and exit +0.02, wait +0.60 node-ms per event; work of process 0 -6.99
