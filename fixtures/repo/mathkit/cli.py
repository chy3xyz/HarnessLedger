import sys
from .calc import add, divide, average, parse_args, format_result


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    op, nums = parse_args(argv)
    if op == "add":
        result = add(nums[0], nums[1])
    elif op == "div":
        result = divide(nums[0], nums[1])
    elif op == "avg":
        result = average(nums)
    else:
        raise ValueError("unknown op: " + op)
    print(format_result(result))


if __name__ == "__main__":
    main()
