from stats import average
from labels import TITLE

def render(values):
    return f"{TITLE}: {average(values)}"
