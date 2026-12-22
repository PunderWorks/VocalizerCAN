// runtime.cpp
// What the C++ runtime asks for in a program with no heap, no exceptions and
// no exit: the wrapper allocates nothing and never returns from vcan_main().
#include <stddef.h>

extern "C" {
void *__dso_handle = nullptr;

// Static objects' destructors would run at exit, which never comes.
int __aeabi_atexit(void *, void (*)(void *), void *) { return 0; }

void __cxa_pure_virtual() {
  for (;;) {
  }
}
}

// Virtual destructors reference these; nothing is ever allocated.
void operator delete(void *) noexcept {}
void operator delete(void *, size_t) noexcept {}
