import { SignIn } from '@clerk/clerk-react';

export const Login = () => {
  return (
    <div className="auth-page">
      <div className="w-full max-w-sm">
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-12 h-12 rounded-2xl bg-primary mb-4">
            <span
              className="material-symbols-outlined text-on-primary text-[22px]"
              style={{ fontVariationSettings: "'FILL' 1" }}
            >
              lightbulb
            </span>
          </div>
          <h1 className="text-2xl font-bold text-on-surface tracking-tight">Welcome back</h1>
          <p className="text-sm text-on-surface-variant mt-1">
            Sign in to your StudyForesight account
          </p>
        </div>
        <SignIn routing="path" path="/login" signUpUrl="/register" forceRedirectUrl="/dashboard" />
      </div>
    </div>
  );
};
