import "@testing-library/jest-dom";

// Polyfill ResizeObserver for Recharts in JSDOM
global.ResizeObserver = class ResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
};

// Node v26 exposes a localStorage getter without backing storage unless --localstorage-file is set
const createMemoryStorage = () => {
  let store = {};
  return {
    getItem: (key) => (key in store ? store[key] : null),
    setItem: (key, value) => {
      store[key] = String(value);
    },
    removeItem: (key) => {
      delete store[key];
    },
    clear: () => {
      store = {};
    },
  };
};

const memStorage = createMemoryStorage();
Object.defineProperty(globalThis, "localStorage", { value: memStorage, configurable: true });
if (typeof window !== "undefined") {
  Object.defineProperty(window, "localStorage", { value: memStorage, configurable: true });
}
