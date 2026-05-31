import argparse
from collections import deque
from typing import Any
from enum import Enum


def read_from_ram(address, b_bits):
    # Reads the whole block including the given address
    block_size = 1 << b_bits

    # find the start address of the block by resetting b offset bits
    offset_mask = ~((1 << b_bits) - 1)
    block_start_address = address & offset_mask

    with open("RAM.dat", "rb") as file:
        file.seek(block_start_address)
        raw_bytes = file.read(block_size)

        # convert binary to byte array
        return list(raw_bytes)



class AccessResult(Enum):
    HIT = 0
    MISS = 1
    EVICT = 2

class Set:
    __slots__ = ['_capacity', '_lines', '_tags']

    def __init__(self, capacity: int):
        self._capacity = capacity
        self._lines = deque()
        self._tags = {}

    def write_to_cache(self, tag, data):
        if tag in self._tags:
            self._tags[tag] = data  # Write Hit: update
            return [AccessResult.HIT]
        else:
            # do nothing (no-write allocate)
            return [AccessResult.MISS]

    def allocate_line(self, tag, data):
        # get data from lower memories (L2 or RAM) and store it
        results = []
        if len(self._lines) >= self._capacity:
            evicted_tag = self._lines.popleft()
            del self._tags[evicted_tag]
            results.append(AccessResult.EVICT)

        self._lines.append(tag)
        self._tags[tag] = data
        return results

    def poll(self, tag):
        data = self._tags.get(tag, None)
        result:AccessResult
        if data is None:
            result = AccessResult.MISS
        else:
            result = AccessResult.HIT
        return data, result

class Cache:
    def __init__(self, s: int, E: int, b: int, next_level=None):
        self.s = s
        self.E = E
        self.b = b
        self.t = 32 - s - b
        self._miss = 0
        self._hit = 0
        self._evict = 0
        self._next_level = next_level
        self.num_sets = 1 << s
        self._name = 'L2' if next_level is None else 'L1'
        self.sets = [Set(capacity=E) for _ in range(self.num_sets)]

    def _decode_address(self, address):
        address_32bit = address & 0xFFFFFFFF
        tag = address_32bit >> (self.s + self.b)
        index_mask = self.num_sets - 1
        index = (address_32bit >> self.b) & index_mask

        return tag, index

    def write_data(self, address, data):

        #STORE (S) op  write-through + no-write allocate

        tag, index = self._decode_address(address)

        # write own cache, returns hit or miss
        results = self.sets[index].write_to_cache(tag, data)

        # update self stats
        if AccessResult.HIT in results:
            self._hit += 1
        elif AccessResult.MISS in results:
            self._miss += 1
            # miss in self, do not get the data from lower memories and store it because of the no-write allocate rule
        # write-trough: write the data to lower memories
        if self._next_level is not None:
            self._next_level.write_data(address, data)

    def read_data(self, address):
        # (L)oad
        tag, index = self._decode_address(address)

        #search in self
        data, result = self.sets[index].poll(tag)

        if result == AccessResult.HIT:
            self._hit += 1
            return data

        elif result == AccessResult.MISS:
            self._miss += 1

            # does not occur in self, search in lower memory
            if self._next_level is not None:
                # self = l1 and next_level = l2
                fetched_data = self._next_level.read_data(address)
            else:
                # self = l2  and next_level = None, so read from RAM
                fetched_data = read_from_ram(address, self.b)

            # allocate that data in self set
            # eviction might occur
            alloc_results = self.sets[index].allocate_line(tag, fetched_data)

            if AccessResult.EVICT in alloc_results:
                self._evict += 1

            return fetched_data
        return None #never happens
    @property
    def miss(self):
        return self._miss
    @property
    def hit(self):
        return self._hit
    @property
    def evict(self):
        return self._evict

def parse_input_args() -> tuple[tuple[Any, Any, Any], tuple[Any, Any, Any], Any]:
    parser = argparse.ArgumentParser(description="L1 and L2 Cache Simulator Arguments")

    parser.add_argument('-L1s', type=int, required=True, help="Number of set index bits for L1 cache")
    parser.add_argument('-L1E', type=int, required=True, help="Associativity for L1 cache (number of lines per set)")
    parser.add_argument('-L1b', type=int, required=True, help="Number of block bits for L1 cache")

    parser.add_argument('-L2s', type=int, required=True, help="Number of set index bits for L2 cache")
    parser.add_argument('-L2E', type=int, required=True, help="Associativity for L2 cache (number of lines per set)")
    parser.add_argument('-L2b', type=int, required=True, help="Number of block bits for L2 cache")

    parser.add_argument('-t', dest='tracefile', type=str, required=True, help="Name of the trace file")

    args = parser.parse_args()


    print("--- Simülatör Başlatılıyor ---")
    print(f"L1 Cache: s={args.L1s}, E={args.L1E}, b={args.L1b}")
    print(f"L2 Cache: s={args.L2s}, E={args.L2E}, b={args.L2b}")
    print(f"Trace Dosyası: {args.tracefile}")
    return (args.L1s, args.L1E, args.L1b), (args.L2s, args.L2E, args.L2b), args.tracefile


def parse_trace_line(line):
    # parse single line of trace file
    line = line.strip()

    if not line:
        return None
    parts = line.replace(',', ' ').split()
    operation = parts[0]
    address = int(parts[1], 16)
    size = int(parts[2])
    data = parts[3] if len(parts) == 4 else None

    return operation, address, size, data

l1d, l1i, l2 = None, None, None

def run_simulation(trace_file_path, op_table:dict):
    if l1d is None or l1i is None: return

    with open(trace_file_path, 'r') as file:
        for line_number, line in enumerate(file, start=1):

            parsed_data = parse_trace_line(line)
            if parsed_data is None:
                continue
            op, addr, size, data = parsed_data

            op_func = op_table.get(op)
            if op_func is None:
                print(f"Unknown operation: {op}")
            else:
                op_func(addr, data)



if __name__ == '__main__':
    (l1s, l1E, l1b), (l2s, l2E, l2b), tracefile_path = parse_input_args()
    l2 = Cache(l2s, l2E, l2b, None)
    l1i = Cache(l1s, l1E, l1b, l2)
    l1d = Cache(l1s, l1E, l1b, l2)

    def handle_M(addr, data):
        l1d.read_data(addr)
        l1d.write_data(addr, data)


    op_table = {
        'L': lambda addr, data: l1d.read_data(addr),
        'I': lambda addr, data: l1i.read_data(addr),
        'S': l1d.write_data,
        'M': handle_M
    }

    run_simulation(tracefile_path, op_table)
    print(f'L1D Hits: {l1d.hit}     L1D Misses: {l1d.miss}      L1D Evictions: {l1d.evict}')
    print(f'L1I Hits: {l1i.hit}     L1I Misses: {l1i.miss}      L1I Evictions: {l1i.evict}')
    print(f'L2 Hits: {l2.hit}     L2 Misses: {l2.miss}      L2 Evictions: {l2.evict}')

    total_l1_accesses = (l1d.hit + l1d.miss) + (l1i.hit + l1i.miss)
    global_misses = l2.miss
    global_miss_rate = (float(global_misses) * 100.0) / total_l1_accesses,
    print(f'Miss Rate: {global_miss_rate}%')