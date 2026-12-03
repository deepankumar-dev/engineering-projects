def is_prime(n, divisor=2):
    """Recursive primality test using the 6k +/- 1 optimization idea, simplified."""
    if n < 2:
        return False
    if divisor * divisor > n:
        return True
    if n % divisor == 0:
        return False
    return is_prime(n, divisor + 1)


def main():
    output = filter(is_prime, range(1, 30))
    print(list(output))


main()
