// Node 26 ships its own global `localStorage`, which stays undefined unless the process was
// started with `--localstorage-file`. It shadows the one jsdom installs, so every component
// that reads `localStorage.getItem` at mount throws "Cannot read properties of undefined" and
// the whole Sidebar suite fails before it asserts anything — five permanently red tests that
// have nothing to do with the code under test.
//
// Give the tests a real in-memory Storage when the environment did not.
if (typeof globalThis.localStorage === "undefined" || globalThis.localStorage === null) {
  const make = () => {
    const store = new Map<string, string>();
    return {
      get length() {
        return store.size;
      },
      key: (i: number) => [...store.keys()][i] ?? null,
      getItem: (k: string) => (store.has(k) ? store.get(k)! : null),
      setItem: (k: string, v: string) => void store.set(k, String(v)),
      removeItem: (k: string) => void store.delete(k),
      clear: () => store.clear(),
    } as Storage;
  };
  Object.defineProperty(globalThis, "localStorage", { value: make(), configurable: true });
  if (typeof window !== "undefined" && !window.localStorage) {
    Object.defineProperty(window, "localStorage", {
      value: globalThis.localStorage,
      configurable: true,
    });
  }
}
