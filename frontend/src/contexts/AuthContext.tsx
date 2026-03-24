import React, { createContext, useContext, useEffect, type ReactNode } from 'react';
import {
  useUser,
  useAuth as useClerkAuth,
  useClerk,
} from '@clerk/clerk-react';
import { api } from '../lib/api';

interface AuthContextType {
  /** Clerk user object, or null when signed out */
  user: ReturnType<typeof useUser>['user'];
  /** True while Clerk is loading the session */
  loading: boolean;
  /** Clerk user ID (sub claim), e.g. "user_xxxx" */
  userId: string | null | undefined;
  /** Sign out the current user */
  logout: () => Promise<void>;
  /** Get the current Clerk session JWT (for API calls) */
  getToken: () => Promise<string | null>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within AuthProvider');
  }
  return context;
};

interface AuthProviderProps {
  children: ReactNode;
}

export const AuthProvider: React.FC<AuthProviderProps> = ({ children }) => {
  const { user, isLoaded } = useUser();
  const { userId, getToken } = useClerkAuth();
  const { signOut } = useClerk();

  const logout = async () => {
    await signOut();
  };

  // Wire the Clerk token getter into the API client once auth is loaded
  useEffect(() => {
    if (isLoaded) {
      api.setTokenGetter(getToken);
    }
  }, [isLoaded, getToken]);

  return (
    <AuthContext.Provider
      value={{
        user,
        loading: !isLoaded,
        userId,
        logout,
        getToken,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};
