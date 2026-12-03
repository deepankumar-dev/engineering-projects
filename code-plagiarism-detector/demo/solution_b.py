# Check whether a number is prime
def check_prime(number):
    # numbers less than 2 are never prime
    if number < 2:
        return False
    # try every possible divisor up to the square root
    for divisor in range(2, int(number ** 0.5) + 1):
        if number % divisor == 0:
            return False
    return True


if __name__ == "__main__":
    # print all primes below 30
    for value in range(1, 30):
        if check_prime(value):
            print(value)
