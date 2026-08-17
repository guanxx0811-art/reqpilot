import '@testing-library/jest-dom';

// Stub getComputedStyle for Ant Design Drawer in jsdom
const noop = () => '';
const stub: CSSStyleDeclaration = {
  getPropertyValue: noop,
  getPropertyPriority: noop,
  removeProperty: noop,
  setProperty: noop,
  item: () => '',
  length: 0,
  cssText: '',
  parentRule: null,
  cssFloat: '',
  // index signature
  [Symbol.iterator]: function* () {},
} as unknown as CSSStyleDeclaration;

Object.defineProperty(window, 'getComputedStyle', {
  value: () => stub,
  writable: true,
  configurable: true,
});

// Stub matchMedia for Ant Design Table / Grid responsive observer in jsdom
Object.defineProperty(window, 'matchMedia', {
  value: (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  }),
  writable: true,
  configurable: true,
});
