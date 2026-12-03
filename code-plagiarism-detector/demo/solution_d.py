import math


def is_prime(n):
    if n < 2:
        return False
    if n in (2, 3):
        return True
    if n % 2 == 0:
        return False
    limit = math.isqrt(n)
    i = 3
    while i <= limit:
        if n % i == 0:
            return False
        i += 2
    return True


def primes_up_to(limit):
    return [n for n in range(2, limit) if is_prime(n)]


if __name__ == "__main__":
    print(primes_up_to(30))
