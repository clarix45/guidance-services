#!/usr/bin/env python3
"""Unit tests for the custom data structures and algorithms.

Run from the project root:

    python tests/test_dsa_core.py
"""
from __future__ import annotations

import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dsa_core import (  # noqa: E402
    BinaryMinHeap,
    FIFOQueue,
    HashTable,
    PriorityScheduler,
    binary_search,
    binary_search_index,
    merge_sort,
)


class FIFOQueueTests(unittest.TestCase):
    def test_returns_items_in_arrival_order(self):
        queue = FIFOQueue()
        for value in ("a", "b", "c"):
            queue.enqueue(value)
        self.assertEqual([queue.dequeue() for _ in range(3)], ["a", "b", "c"])

    def test_empty_queue_returns_none(self):
        self.assertIsNone(FIFOQueue().dequeue())

    def test_size_and_peek(self):
        queue = FIFOQueue()
        self.assertEqual(queue.size(), 0)
        self.assertIsNone(queue.peek())
        queue.enqueue(1)
        queue.enqueue(2)
        self.assertEqual(queue.size(), 2)
        self.assertEqual(queue.peek(), 1)
        self.assertEqual(queue.size(), 2)

    def test_to_list_does_not_mutate(self):
        queue = FIFOQueue()
        for value in (1, 2, 3):
            queue.enqueue(value)
        self.assertEqual(queue.to_list(), [1, 2, 3])
        self.assertEqual(queue.size(), 3)

    def test_interleaved_operations(self):
        queue = FIFOQueue()
        queue.enqueue("a")
        queue.enqueue("b")
        self.assertEqual(queue.dequeue(), "a")
        queue.enqueue("c")
        self.assertEqual(queue.dequeue(), "b")
        self.assertEqual(queue.dequeue(), "c")
        self.assertIsNone(queue.dequeue())

    def test_1000_items_keep_order(self):
        queue = FIFOQueue()
        for index in range(1000):
            queue.enqueue(index)
        drained = [queue.dequeue() for _ in range(1000)]
        self.assertEqual(drained, list(range(1000)))


class HashTableTests(unittest.TestCase):
    def test_insert_and_get(self):
        table = HashTable()
        table.insert("GR-001", {"id": 1})
        self.assertEqual(table.get("GR-001"), {"id": 1})
        self.assertIsNone(table.get("GR-999"))

    def test_update_existing_key_does_not_grow(self):
        table = HashTable()
        table.insert("k", 1)
        size_before = table.size()
        table.insert("k", 2)
        self.assertEqual(table.get("k"), 2)
        self.assertEqual(table.size(), size_before)

    def test_contains_and_delete(self):
        table = HashTable()
        table.insert("k", 1)
        self.assertTrue(table.contains("k"))
        self.assertTrue(table.delete("k"))
        self.assertFalse(table.contains("k"))
        self.assertFalse(table.delete("k"))

    def test_collision_chaining(self):
        table = HashTable(initial_capacity=8)
        # Force several keys into the same bucket.
        keys = [f"key{index}" for index in range(50)]
        for index, key in enumerate(keys):
            table.insert(key, index)
        for index, key in enumerate(keys):
            self.assertEqual(table.get(key), index)

    def test_resizes_above_075_load_factor(self):
        table = HashTable(initial_capacity=8)
        for index in range(100):
            table.insert(f"k{index}", index)
        self.assertGreater(table.capacity, 8)
        self.assertLessEqual(table.load_factor(), 0.75)
        self.assertEqual(table.size(), 100)

    def test_values_returns_every_value(self):
        table = HashTable()
        for index in range(20):
            table.insert(f"k{index}", index)
        self.assertEqual(sorted(table.values()), list(range(20)))
        self.assertEqual(len(table.keys()), 20)

    def test_stats_reports_occupancy(self):
        table = HashTable(initial_capacity=8)
        for index in range(8):
            table.insert(f"k{index}", index)
        stats = table.stats()
        self.assertEqual(stats["size"], 8)
        self.assertGreaterEqual(stats["buckets_used"], 1)
        self.assertLessEqual(stats["load_factor"], 0.75)


class BinaryMinHeapTests(unittest.TestCase):
    def test_extracts_by_priority_then_arrival(self):
        heap = BinaryMinHeap()
        heap.push(3, 1, "routine")
        heap.push(1, 2, "urgent-late")
        heap.push(1, 1, "urgent-early")
        heap.push(2, 1, "elevated")
        self.assertEqual(heap.pop(), "urgent-early")
        self.assertEqual(heap.pop(), "urgent-late")
        self.assertEqual(heap.pop(), "elevated")
        self.assertEqual(heap.pop(), "routine")

    def test_empty_heap(self):
        heap = BinaryMinHeap()
        self.assertIsNone(heap.pop())
        self.assertIsNone(heap.peek())
        self.assertTrue(heap.is_empty())

    def test_peek_does_not_remove(self):
        heap = BinaryMinHeap()
        heap.push(2, 5, "x")
        self.assertEqual(heap.peek(), "x")
        self.assertEqual(heap.size(), 1)

    def test_duplicate_priority_is_fifo_by_arrival(self):
        heap = BinaryMinHeap()
        for seq in (5, 2, 9, 1):
            heap.push(2, seq, f"p2-{seq}")
        order = [heap.pop() for _ in range(4)]
        self.assertEqual(order, ["p2-1", "p2-2", "p2-5", "p2-9"])

    def test_1000_items_extract_sorted(self):
        heap = BinaryMinHeap()
        rng = random.Random(11)
        expected = [(rng.choice([1, 2, 3]), seq, f"item{seq}") for seq in range(1000)]
        rng.shuffle(expected)
        for priority, seq, item in expected:
            heap.push(priority, seq, item)
        drained = [heap.pop() for _ in range(1000)]
        self.assertEqual(drained, [item for _, _, item in sorted(expected)])

    def test_to_ordered_list_matches_extraction(self):
        heap = BinaryMinHeap()
        for seq in range(10):
            heap.push((seq % 3) + 1, seq, seq)
        ordered = heap.to_ordered_list()
        self.assertEqual(heap.size(), 10)
        self.assertEqual(ordered, [entry[2] for entry in sorted(heap.heap)])


class MergeSortTests(unittest.TestCase):
    def test_sorts_numbers(self):
        self.assertEqual(merge_sort([5, 2, 9, 1]), [1, 2, 5, 9])

    def test_empty_and_single(self):
        self.assertEqual(merge_sort([]), [])
        self.assertEqual(merge_sort([7]), [7])

    def test_stability_with_equal_keys(self):
        records = [
            {"day": "Mon", "seq": 1},
            {"day": "Tue", "seq": 2},
            {"day": "Mon", "seq": 3},
        ]
        ordered = merge_sort(records, key_func=lambda record: record["day"])
        self.assertEqual([record["seq"] for record in ordered], [1, 3, 2])

    def test_multi_key(self):
        records = [{"p": 2, "s": 2}, {"p": 1, "s": 5}, {"p": 1, "s": 1}]
        ordered = merge_sort(records, key_func=lambda record: (record["p"], record["s"]))
        self.assertEqual([(record["p"], record["s"]) for record in ordered], [(1, 1), (1, 5), (2, 2)])

    def test_reverse(self):
        self.assertEqual(merge_sort([1, 3, 2], reverse=True), [3, 2, 1])

    def test_1000_items_match_python_sorted(self):
        rng = random.Random(3)
        values = [rng.randint(0, 999) for _ in range(1000)]
        self.assertEqual(merge_sort(values), sorted(values))


class BinarySearchTests(unittest.TestCase):
    def test_first_middle_last(self):
        data = [10, 20, 30, 40, 50]
        for target in (10, 30, 50):
            self.assertEqual(binary_search(data, target), target)

    def test_missing_value_returns_none(self):
        self.assertIsNone(binary_search([10, 20, 30], 25))
        self.assertIsNone(binary_search([10, 20, 30], 5))
        self.assertIsNone(binary_search([10, 20, 30], 35))

    def test_empty_list(self):
        self.assertIsNone(binary_search([], 1))

    def test_even_length(self):
        self.assertEqual(binary_search([1, 2, 3, 4], 3), 3)
        self.assertIsNone(binary_search([1, 2, 3, 4], 0))

    def test_with_key_func(self):
        records = [{"ref": "A"}, {"ref": "B"}, {"ref": "C"}]
        found = binary_search(records, "B", key_func=lambda record: record["ref"])
        self.assertEqual(found, {"ref": "B"})

    def test_index_variant(self):
        self.assertEqual(binary_search_index([1, 2, 3], 2), 1)
        self.assertEqual(binary_search_index([1, 2, 3], 9), -1)


class PrioritySchedulerTests(unittest.TestCase):
    def test_priority_heap_is_served_first(self):
        scheduler = PriorityScheduler()
        scheduler.enqueue({"reference": "routine", "priority_level": 3, "arrival_seq": 1})
        scheduler.enqueue({"reference": "urgent", "priority_level": 1, "arrival_seq": 2})
        self.assertEqual(scheduler.call_next()["reference"], "urgent")
        self.assertEqual(scheduler.call_next()["reference"], "routine")

    def test_fifo_fallback(self):
        scheduler = PriorityScheduler()
        scheduler.enqueue({"reference": "first", "priority_level": 3, "arrival_seq": 1})
        scheduler.enqueue({"reference": "second", "priority_level": 3, "arrival_seq": 2})
        self.assertEqual(scheduler.call_next()["reference"], "first")
        self.assertEqual(scheduler.call_next()["reference"], "second")

    def test_skips_records_that_are_no_longer_waiting(self):
        scheduler = PriorityScheduler()
        scheduler.enqueue({"reference": "done", "priority_level": 1, "arrival_seq": 1, "status": "Completed"})
        scheduler.enqueue({"reference": "waiting", "priority_level": 3, "arrival_seq": 2, "status": "New"})
        picked = scheduler.call_next(lambda record: record["status"] == "New")
        self.assertEqual(picked["reference"], "waiting")

    def test_empty_scheduler(self):
        self.assertIsNone(PriorityScheduler().call_next())

    def test_snapshot_separates_lanes(self):
        scheduler = PriorityScheduler()
        scheduler.enqueue({"reference": "p1", "priority_level": 1, "arrival_seq": 1})
        scheduler.enqueue({"reference": "r1", "priority_level": 3, "arrival_seq": 2})
        snapshot = scheduler.snapshot()
        self.assertEqual([record["reference"] for record in snapshot["priority_lane"]], ["p1"])
        self.assertEqual([record["reference"] for record in snapshot["routine_lane"]], ["r1"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
