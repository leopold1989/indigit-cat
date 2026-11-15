#pragma once
#include <atomic>
#include <cstdlib>
#include <new>

namespace allocation_probe {
std::atomic<bool> enabled{false};
std::atomic<std::size_t> calls{0}, bytes{0};
}
void* operator new(std::size_t size) {
    void* memory = std::malloc(size == 0 ? 1 : size);
    if (!memory)
        throw std::bad_alloc();
    if (allocation_probe::enabled.load(std::memory_order_relaxed)) {
        allocation_probe::calls.fetch_add(1, std::memory_order_relaxed);
        allocation_probe::bytes.fetch_add(size, std::memory_order_relaxed);
    }
    return memory;
}
void operator delete(void* memory) noexcept { std::free(memory); }
void operator delete(void* memory, std::size_t) noexcept { std::free(memory); }
