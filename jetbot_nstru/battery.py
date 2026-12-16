"""Same approximate 3S voltage scale as the first workshop exercise."""
import math

EMPTY_V = 10.5
FULL_V = 12.6


def battery_percent(voltage):
    return max(0., min(100., (voltage - EMPTY_V) / (FULL_V - EMPTY_V) * 100))


def battery_labels(voltage):
    if voltage is None or not math.isfinite(voltage) or not 0 < voltage <= 13.3:
        return "--.--V", "--%"
    return "{:.2f}V".format(voltage), "{:.0f}%".format(battery_percent(voltage))
