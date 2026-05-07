import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import { Login } from '../pages/Login';
import { AuthProvider } from '../contexts/AuthContext';

vi.mock('../lib/api', () => ({
  api: {
    setTokenGetter: vi.fn(),
  },
}));

const renderLogin = () => {
  return render(
    <BrowserRouter>
      <AuthProvider>
        <Login />
      </AuthProvider>
    </BrowserRouter>,
  );
};

describe('Login', () => {
  it('renders welcome heading', () => {
    renderLogin();
    expect(screen.getByText('Welcome back')).toBeInTheDocument();
  });

  it('renders sign in subtitle', () => {
    renderLogin();
    expect(screen.getByText('Sign in to your StudyForesight account')).toBeInTheDocument();
  });

  it('renders the Clerk SignIn component mount point', () => {
    renderLogin();
    // Clerk SignIn is mocked to return null in setup.ts;
    // verify the outer container renders without crashing.
    expect(document.querySelector('.auth-page')).toBeInTheDocument();
  });

  it('renders the lightbulb icon', () => {
    renderLogin();
    expect(screen.getByText('lightbulb')).toBeInTheDocument();
  });
});
