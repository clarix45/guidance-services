"""Custom data structures and algorithms for the Guidance Services system.

Everything the project is graded on is implemented here from scratch: no
``list.sort``, no ``bisect``, no ``heapq``, no ``collections.deque``.

Components
----------
FIFOQueue         linked-list queue, O(1) enqueue/dequeue (routine intake lane)
HashTable         separate chaining, resizes at load factor 0.75 (O(1) lookup)
BinaryMinHeap     array-backed heap ordered by (priority, arrival) (urgent lane)
merge_sort        stable O(n log n) sort used for every ordered listing
binary_search     O(log n) search over a sorted list
PriorityScheduler glue: urgent cases come from the heap first, then FIFO
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# FIFO queue (singly linked list)
# ---------------------------------------------------------------------------


class QueueNode:
    """One node in the linked list backing :class:`FIFOQueue`."""

    __slots__ = ("data", "next")

    def __init__(self, data: Any) -> None:
        self.data = data
        self.next: Optional["QueueNode"] = None


class FIFOQueue:
    """First-in, first-out queue with O(1) enqueue and dequeue.

    A Python ``list.pop(0)`` is O(n) because every element shifts; routine
    guidance requests must keep strict arrival order without that cost, so the
    queue is a linked list with ``front`` and ``rear`` pointers.
    """

    def __init__(self) -> None:
        self.front: Optional[QueueNode] = None
        self.rear: Optional[QueueNode] = None
        self._size: int = 0

    def enqueue(self, item: Any) -> None:
        node = QueueNode(item)
        if self.rear is None:
            self.front = node
            self.rear = node
        else:
            self.rear.next = node
            self.rear = node
        self._size += 1

    def dequeue(self) -> Optional[Any]:
        if self.front is None:
            return None
        node = self.front
        self.front = node.next
        if self.front is None:
            self.rear = None
        self._size -= 1
        return node.data

    def peek(self) -> Optional[Any]:
        return None if self.front is None else self.front.data

    def is_empty(self) -> bool:
        return self._size == 0

    def size(self) -> int:
        return self._size

    def to_list(self) -> List[Any]:
        """Return the items in order without mutating the queue."""
        items: List[Any] = []
        node = self.front
        while node is not None:
            items.append(node.data)
            node = node.next
        return items

    def __len__(self) -> int:
        return self._size


# ---------------------------------------------------------------------------
# Hash table (separate chaining)
# ---------------------------------------------------------------------------


class HashTable:
    """String-keyed hash table using separate chaining and dynamic resizing.

    The guidance counter looks records up by reference number, queue number, or
    student ID. A linear scan over the logbook grows with every new record; this
    table keeps the lookup O(1) on average.
    """

    def __init__(self, initial_capacity: int = 32) -> None:
        self.capacity: int = max(8, initial_capacity)
        self.buckets: List[List[Tuple[str, Any]]] = [[] for _ in range(self.capacity)]
        self._size: int = 0

    def _hash(self, key: str) -> int:
        """Polynomial rolling hash: h = h * 31 + ord(ch), modulo capacity."""
        value = 0
        for char in str(key):
            value = (value * 31 + ord(char)) % self.capacity
        return value

    def _resize(self) -> None:
        old_buckets = self.buckets
        self.capacity *= 2
        self.buckets = [[] for _ in range(self.capacity)]
        self._size = 0
        for bucket in old_buckets:
            for key, value in bucket:
                self.insert(key, value)

    def insert(self, key: str, value: Any) -> None:
        if (self._size + 1) / self.capacity > 0.75:
            self._resize()
        bucket = self.buckets[self._hash(key)]
        for index, (existing_key, _) in enumerate(bucket):
            if existing_key == key:
                bucket[index] = (key, value)
                return
        bucket.append((key, value))
        self._size += 1

    def get(self, key: str) -> Optional[Any]:
        bucket = self.buckets[self._hash(key)]
        for existing_key, value in bucket:
            if existing_key == key:
                return value
        return None

    def contains(self, key: str) -> bool:
        bucket = self.buckets[self._hash(key)]
        return any(existing_key == key for existing_key, _ in bucket)

    def delete(self, key: str) -> bool:
        bucket = self.buckets[self._hash(key)]
        for index, (existing_key, _) in enumerate(bucket):
            if existing_key == key:
                bucket.pop(index)
                self._size -= 1
                return True
        return False

    def keys(self) -> List[str]:
        return [key for bucket in self.buckets for key, _ in bucket]

    def values(self) -> List[Any]:
        return [value for bucket in self.buckets for _, value in bucket]

    def size(self) -> int:
        return self._size

    def load_factor(self) -> float:
        return round(self._size / self.capacity, 3)

    def stats(self) -> Dict[str, Any]:
        """Bucket occupancy, used by the live visualization endpoint."""
        used = sum(1 for bucket in self.buckets if bucket)
        longest = max((len(bucket) for bucket in self.buckets), default=0)
        return {
            "capacity": self.capacity,
            "size": self._size,
            "buckets_used": used,
            "longest_chain": longest,
            "load_factor": self.load_factor(),
        }


# ---------------------------------------------------------------------------
# Binary min-heap (priority queue)
# ---------------------------------------------------------------------------


class BinaryMinHeap:
    """Array-backed min-heap ordered by ``(priority_level, arrival_seq)``.

    Priority 1 (crisis / urgent) is extracted before priority 2 (elevated) and
    both come before routine work, which never enters the heap. Equal priorities
    are still served first-come, first-served because ``arrival_seq`` is part of
    the ordering key.
    """

    def __init__(self) -> None:
        self.heap: List[Tuple[int, int, Any]] = []

    def _higher_priority(self, left: int, right: int) -> bool:
        return (self.heap[left][0], self.heap[left][1]) < (
            self.heap[right][0],
            self.heap[right][1],
        )

    def _heapify_up(self, index: int) -> None:
        while index > 0:
            parent = (index - 1) // 2
            if self._higher_priority(index, parent):
                self.heap[index], self.heap[parent] = self.heap[parent], self.heap[index]
                index = parent
            else:
                break

    def _heapify_down(self, index: int) -> None:
        size = len(self.heap)
        while True:
            smallest = index
            left = 2 * index + 1
            right = 2 * index + 2
            if left < size and self._higher_priority(left, smallest):
                smallest = left
            if right < size and self._higher_priority(right, smallest):
                smallest = right
            if smallest == index:
                break
            self.heap[index], self.heap[smallest] = self.heap[smallest], self.heap[index]
            index = smallest

    def push(self, priority_level: int, arrival_seq: int, item: Any) -> None:
        self.heap.append((priority_level, arrival_seq, item))
        self._heapify_up(len(self.heap) - 1)

    def pop(self) -> Optional[Any]:
        if not self.heap:
            return None
        root = self.heap[0][2]
        last = self.heap.pop()
        if self.heap:
            self.heap[0] = last
            self._heapify_down(0)
        return root

    def peek(self) -> Optional[Any]:
        return None if not self.heap else self.heap[0][2]

    def is_empty(self) -> bool:
        return not self.heap

    def size(self) -> int:
        return len(self.heap)

    def to_ordered_list(self) -> List[Any]:
        """Snapshot the heap in extraction order without mutating it."""
        ordered = merge_sort(self.heap, key_func=lambda entry: (entry[0], entry[1]))
        return [entry[2] for entry in ordered]


# ---------------------------------------------------------------------------
# Sorting and searching
# ---------------------------------------------------------------------------


def merge_sort(
    items: List[Any],
    key_func: Callable[[Any], Any] = lambda item: item,
    reverse: bool = False,
) -> List[Any]:
    """Stable top-down merge sort, O(n log n) time and O(n) space.

    Stability matters for the guidance log: two requests filed on the same day
    must keep their arrival order after sorting by date.
    """
    if len(items) <= 1:
        return list(items)

    middle = len(items) // 2
    left = merge_sort(items[:middle], key_func=key_func, reverse=reverse)
    right = merge_sort(items[middle:], key_func=key_func, reverse=reverse)
    return _merge(left, right, key_func, reverse)


def _merge(
    left: List[Any],
    right: List[Any],
    key_func: Callable[[Any], Any],
    reverse: bool,
) -> List[Any]:
    merged: List[Any] = []
    i = j = 0
    while i < len(left) and j < len(right):
        left_key = key_func(left[i])
        right_key = key_func(right[j])
        take_left = left_key >= right_key if reverse else left_key <= right_key
        if take_left:
            merged.append(left[i])
            i += 1
        else:
            merged.append(right[j])
            j += 1
    merged.extend(left[i:])
    merged.extend(right[j:])
    return merged


def binary_search(
    sorted_items: List[Any],
    target: Any,
    key_func: Callable[[Any], Any] = lambda item: item,
) -> Optional[Any]:
    """Return the matching item, or ``None``. O(log n) over a sorted list."""
    low, high = 0, len(sorted_items) - 1
    while low <= high:
        middle = (low + high) // 2
        current = key_func(sorted_items[middle])
        if current == target:
            return sorted_items[middle]
        if current < target:
            low = middle + 1
        else:
            high = middle - 1
    return None


def binary_search_index(
    sorted_items: List[Any],
    target: Any,
    key_func: Callable[[Any], Any] = lambda item: item,
) -> int:
    """Return the index of the match, or -1. Used by the benchmark endpoint."""
    low, high = 0, len(sorted_items) - 1
    while low <= high:
        middle = (low + high) // 2
        current = key_func(sorted_items[middle])
        if current == target:
            return middle
        if current < target:
            low = middle + 1
        else:
            high = middle - 1
    return -1


# ---------------------------------------------------------------------------
# Scheduling policy
# ---------------------------------------------------------------------------


class PriorityScheduler:
    """Serve urgent cases (heap) before routine cases (FIFO).

    The scheduler never decides what "waiting" means; the caller passes an
    ``is_waiting`` predicate so stale records can be skipped without a separate
    cleanup pass.
    """

    def __init__(self) -> None:
        self.heap = BinaryMinHeap()
        self.fifo = FIFOQueue()

    def enqueue(self, record: Dict[str, Any]) -> None:
        priority = int(record.get("priority_level", 3))
        if priority in (1, 2):
            self.heap.push(priority, int(record.get("arrival_seq", 0)), record)
        else:
            self.fifo.enqueue(record)

    def call_next(self, is_waiting: Callable[[Dict[str, Any]], bool] = lambda record: True) -> Optional[Dict[str, Any]]:
        while True:
            candidate = self.heap.pop()
            if candidate is None:
                break
            if is_waiting(candidate):
                return candidate
        while True:
            candidate = self.fifo.dequeue()
            if candidate is None:
                return None
            if is_waiting(candidate):
                return candidate

    def snapshot(self) -> Dict[str, List[Dict[str, Any]]]:
        return {
            "priority_lane": self.heap.to_ordered_list(),
            "routine_lane": self.fifo.to_list(),
        }

    def clear(self) -> None:
        self.heap = BinaryMinHeap()
        self.fifo = FIFOQueue()
