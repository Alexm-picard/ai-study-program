import { afterEach, vi } from 'vitest';
import { cleanup } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';

// ---------------------------------------------------------------------------
// Mock Clerk before any component import so AuthProvider doesn't need
// a real ClerkProvider in the test tree.
// ---------------------------------------------------------------------------
vi.mock('@clerk/clerk-react', () => ({
  useUser: () => ({
    user: { id: 'user_test', firstName: 'Test', lastName: 'User', emailAddresses: [] },
    isLoaded: true,
  }),
  useAuth: () => ({
    userId: 'user_test',
    getToken: async () => 'mock-jwt-token',
    isLoaded: true,
    isSignedIn: true,
  }),
  useClerk: () => ({
    signOut: async () => undefined,
  }),
  ClerkProvider: ({ children }: { children: React.ReactNode }) => children,
  // Clerk UI components used directly in pages
  SignIn: () => null,
  SignUp: () => null,
  UserButton: () => null,
  UserProfile: () => null,
}));

// jsdom does not implement scrollIntoView — stub it globally
window.HTMLElement.prototype.scrollIntoView = vi.fn();

// jsdom does not implement IntersectionObserver — stub it globally
class IntersectionObserverMock {
  observe = vi.fn();
  unobserve = vi.fn();
  disconnect = vi.fn();
  constructor(_cb: IntersectionObserverCallback, _options?: IntersectionObserverInit) {}
}
vi.stubGlobal('IntersectionObserver', IntersectionObserverMock);

// Cleanup after each test
afterEach(() => {
  cleanup();
});
