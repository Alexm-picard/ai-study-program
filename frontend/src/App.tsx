import { lazy, Suspense } from 'react';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider } from './contexts/AuthContext';
import { ThemeProvider } from './contexts/ThemeContext';
import { ProtectedRoute } from './components/ProtectedRoute';
import { PageSkeleton } from './components/PageSkeleton';
import { RouteErrorBoundary } from './components/ErrorFallback';
import { queryClient } from './lib/queryClient';
import { ToastContainer } from './components/ui/Toast';
import { usePageView } from './hooks/usePostHog';

// ---------------------------------------------------------------------------
// Lazy-loaded page components — each becomes its own JS chunk so the initial
// bundle stays small and pages only load when the user navigates to them.
// ---------------------------------------------------------------------------
const Login = lazy(() => import('./pages/Login').then((m) => ({ default: m.Login })));
const Register = lazy(() => import('./pages/Register').then((m) => ({ default: m.Register })));
const Landing = lazy(() => import('./pages/Landing').then((m) => ({ default: m.Landing })));
const Home = lazy(() => import('./pages/Home').then((m) => ({ default: m.Home })));
const Documents = lazy(() => import('./pages/Documents').then((m) => ({ default: m.Documents })));
const Study = lazy(() => import('./pages/Study').then((m) => ({ default: m.Study })));
const Flashcards = lazy(() =>
  import('./pages/Flashcards').then((m) => ({ default: m.Flashcards })),
);
const GoogleDrive = lazy(() =>
  import('./pages/GoogleDrive').then((m) => ({ default: m.GoogleDrive })),
);
const DocumentView = lazy(() =>
  import('./pages/DocumentView').then((m) => ({ default: m.DocumentView })),
);
const Settings = lazy(() => import('./pages/Settings').then((m) => ({ default: m.Settings })));
const Account = lazy(() => import('./pages/Account').then((m) => ({ default: m.Account })));
const History = lazy(() => import('./pages/History').then((m) => ({ default: m.History })));
const Privacy = lazy(() => import('./pages/Privacy').then((m) => ({ default: m.Privacy })));
const Terms = lazy(() => import('./pages/Terms').then((m) => ({ default: m.Terms })));
const StudyPack = lazy(() => import('./pages/StudyPack').then((m) => ({ default: m.StudyPack })));
const StudyDocs = lazy(() => import('./pages/StudyDocs').then((m) => ({ default: m.StudyDocs })));
const Analytics = lazy(() => import('./pages/Analytics').then((m) => ({ default: m.Analytics })));
const EvalDashboard = lazy(() =>
  import('./pages/EvalDashboard').then((m) => ({ default: m.EvalDashboard })),
);
const HowItWorks = lazy(() =>
  import('./pages/HowItWorks').then((m) => ({ default: m.HowItWorks })),
);
const NotFound = lazy(() => import('./pages/NotFound').then((m) => ({ default: m.NotFound })));

/** Wraps a page with a per-route error boundary + Suspense skeleton. */
function Page({ children }: { children: React.ReactNode }) {
  return (
    <RouteErrorBoundary>
      <Suspense fallback={<PageSkeleton />}>{children}</Suspense>
    </RouteErrorBoundary>
  );
}

function AppRoutes() {
  usePageView();

  return (
    <Routes>
      <Route
        path="/"
        element={
          <Page>
            <Landing />
          </Page>
        }
      />
      <Route
        path="/login/*"
        element={
          <Page>
            <Login />
          </Page>
        }
      />
      <Route
        path="/register/*"
        element={
          <Page>
            <Register />
          </Page>
        }
      />
      <Route
        path="/dashboard"
        element={
          <Page>
            <ProtectedRoute>
              <Home />
            </ProtectedRoute>
          </Page>
        }
      />
      <Route
        path="/documents"
        element={
          <Page>
            <ProtectedRoute>
              <Documents />
            </ProtectedRoute>
          </Page>
        }
      />
      <Route
        path="/study"
        element={
          <Page>
            <ProtectedRoute>
              <Study />
            </ProtectedRoute>
          </Page>
        }
      />
      <Route
        path="/flashcards"
        element={
          <Page>
            <ProtectedRoute>
              <Flashcards />
            </ProtectedRoute>
          </Page>
        }
      />
      <Route
        path="/documents/:documentId/view"
        element={
          <Page>
            <ProtectedRoute>
              <DocumentView />
            </ProtectedRoute>
          </Page>
        }
      />
      <Route
        path="/drive"
        element={
          <Page>
            <ProtectedRoute>
              <GoogleDrive />
            </ProtectedRoute>
          </Page>
        }
      />
      <Route
        path="/settings"
        element={
          <Page>
            <ProtectedRoute>
              <Settings />
            </ProtectedRoute>
          </Page>
        }
      />
      <Route
        path="/account"
        element={
          <Page>
            <ProtectedRoute>
              <Account />
            </ProtectedRoute>
          </Page>
        }
      />
      <Route
        path="/history"
        element={
          <Page>
            <ProtectedRoute>
              <History />
            </ProtectedRoute>
          </Page>
        }
      />
      <Route
        path="/study-pack"
        element={
          <Page>
            <ProtectedRoute>
              <StudyPack />
            </ProtectedRoute>
          </Page>
        }
      />
      <Route
        path="/docs"
        element={
          <Page>
            <ProtectedRoute>
              <StudyDocs />
            </ProtectedRoute>
          </Page>
        }
      />
      <Route
        path="/docs/:docId"
        element={
          <Page>
            <ProtectedRoute>
              <StudyDocs />
            </ProtectedRoute>
          </Page>
        }
      />
      <Route
        path="/privacy"
        element={
          <Page>
            <Privacy />
          </Page>
        }
      />
      <Route
        path="/terms"
        element={
          <Page>
            <Terms />
          </Page>
        }
      />
      <Route
        path="/analytics"
        element={
          <Page>
            <ProtectedRoute>
              <Analytics />
            </ProtectedRoute>
          </Page>
        }
      />
      <Route
        path="/eval"
        element={
          <Page>
            <ProtectedRoute>
              <EvalDashboard />
            </ProtectedRoute>
          </Page>
        }
      />
      <Route
        path="/how-it-works"
        element={
          <Page>
            <HowItWorks />
          </Page>
        }
      />
      <Route
        path="*"
        element={
          <Page>
            <NotFound />
          </Page>
        }
      />
    </Routes>
  );
}

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <BrowserRouter>
          <AuthProvider>
            {/* Skip-to-content link for keyboard/screen reader users */}
            <a
              href="#main-content"
              className="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 focus:z-[200] focus:px-4 focus:py-2 focus:bg-indigo-600 focus:text-white focus:rounded-lg focus:text-sm focus:font-medium"
            >
              Skip to main content
            </a>
            <AppRoutes />
            <ToastContainer />
          </AuthProvider>
        </BrowserRouter>
      </ThemeProvider>
    </QueryClientProvider>
  );
}

export default App;
