PRECISION = 2


def add(a, b):
    return a + b


def divide(a, b):
    return a / b


def average(values):
    if not values:
        raise ValueError("empty values")
    return sum(values) / len(values)


def parse_args(argv):
    op = argv[0]
    nums = [float(x) for x in argv[1:]]
    return op, nums


def format_result(value):
    return f"{value:.{PRECISION}f}"
