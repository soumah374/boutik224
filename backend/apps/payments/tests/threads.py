"""Deux écritures réellement concurrentes, pour les tests de verrous (`transaction=True`)."""

import threading
from contextlib import suppress

from django.db import connection

_MEET_SECONDS = 1


def meeting(function):
    """`function` suivie d'un rendez-vous entre les deux fils. Sous verrou, le second n'arrive pas
    à temps : le rendez-vous est abandonné et l'ordre reste séquentiel."""
    barrier = threading.Barrier(2)

    def wrapper(*args, **kwargs):
        result = function(*args, **kwargs)
        with suppress(threading.BrokenBarrierError):
            barrier.wait(timeout=_MEET_SECONDS)
        return result

    return wrapper


def together(*calls):
    """Exécute les appels en parallèle ; renvoie le résultat ou l'exception de chacun."""
    outcomes: list = [None] * len(calls)

    def run(index, call):
        try:
            outcomes[index] = call()
        except Exception as exc:  # noqa: BLE001 - l'exception est le résultat observé
            outcomes[index] = exc
        finally:
            connection.close()

    threads = [threading.Thread(target=run, args=item) for item in enumerate(calls)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    return outcomes
