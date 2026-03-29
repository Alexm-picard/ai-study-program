import { useState, useEffect } from 'react';
import { Link, Navigate } from 'react-router-dom';
import { useTheme } from '../contexts/ThemeContext';
import { useAuth } from '../contexts/AuthContext';

// ── Types ──────────────────────────────────────────────────────────────────

interface FeatureCardProps {
  icon: string;
  title: string;
  description: string;
  accentClass: string;
}

interface StepProps {
  number: number;
  title: string;
  description: string;
}

// ── Feature card ──────────────────────────────────────────────────────────

function FeatureCard({ icon, title, description, accentClass }: FeatureCardProps) {
  return (
    <div className="landing-card group">
      <div className={`landing-card-icon ${accentClass}`}>
        <span
          className="material-symbols-outlined"
          style={{ fontVariationSettings: "'FILL' 1", fontSize: '20px' }}
        >
          {icon}
        </span>
      </div>
      <h3 className="landing-card-title">{title}</h3>
      <p className="landing-card-desc">{description}</p>
    </div>
  );
}

// ── Step ──────────────────────────────────────────────────────────────────

function Step({ number, title, description }: StepProps) {
  return (
    <div className="landing-step">
      <div className="landing-step-number">
        <span>{number}</span>
      </div>
      <div className="landing-step-content">
        <h3 className="landing-step-title">{title}</h3>
        <p className="landing-step-desc">{description}</p>
      </div>
    </div>
  );
}

// ── Theme toggle button ───────────────────────────────────────────────────

function ThemeToggle() {
  const { theme, toggleTheme } = useTheme();
  return (
    <button
      onClick={toggleTheme}
      className="landing-theme-toggle"
      aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
    >
      <span
        className="material-symbols-outlined"
        style={{ fontVariationSettings: "'FILL' 1", fontSize: '18px' }}
      >
        {theme === 'dark' ? 'light_mode' : 'dark_mode'}
      </span>
    </button>
  );
}

// ── Navbar ────────────────────────────────────────────────────────────────

function LandingNav() {
  const [scrolled, setScrolled] = useState(false);
  const { theme } = useTheme();

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 10);
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  const scrolledBg = theme === 'dark'
    ? 'bg-zinc-950/90 backdrop-blur-xl border-b border-white/[0.06]'
    : 'bg-white/90 backdrop-blur-xl border-b border-black/[0.06]';

  return (
    <nav
      className={`
        fixed top-0 left-0 right-0 z-50
        transition-all duration-200
        ${scrolled ? scrolledBg : 'bg-transparent'}
      `}
    >
      <div className="max-w-6xl mx-auto px-5 sm:px-8 h-16 flex items-center justify-between">
        {/* Brand */}
        <Link to="/" className="flex items-center gap-2.5 flex-shrink-0">
          <div className="w-8 h-8 rounded-xl bg-violet-600 flex items-center justify-center shadow-lg shadow-violet-900/40">
            <span
              className="material-symbols-outlined text-white"
              style={{ fontVariationSettings: "'FILL' 1", fontSize: '17px' }}
            >
              lightbulb
            </span>
          </div>
          <span className="landing-brand-name brand-wordmark text-lg"><span className="brand-study">Study</span><span className="brand-foresight">Foresight</span></span>
        </Link>

        {/* Desktop CTAs */}
        <div className="hidden sm:flex items-center gap-3">
          <Link to="/login" className="landing-nav-link">
            Sign in
          </Link>
          <Link to="/register" className="landing-btn-primary">
            Get started free
          </Link>
          <ThemeToggle />
        </div>

        {/* Mobile CTAs */}
        <div className="sm:hidden flex items-center gap-2">
          <Link to="/login" className="landing-nav-link text-sm px-2 py-1.5">
            Sign in
          </Link>
          <Link to="/register" className="landing-btn-primary text-xs px-3 py-1.5">
            Get started
          </Link>
          <ThemeToggle />
        </div>
      </div>
    </nav>
  );
}

// ── Social proof logos (placeholder text-based) ────────────────────────────

function SocialProofStrip() {
  const stats = [
    { value: '10,000+', label: 'Active learners' },
    { value: '2M+', label: 'Flashcards reviewed' },
    { value: '50+', label: 'File formats supported' },
    { value: '4.9★', label: 'Average rating' },
  ];

  return (
    <div className="landing-social-strip">
      <div className="max-w-6xl mx-auto px-5 sm:px-8">
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-8 sm:gap-0 sm:divide-x sm:divide-white/[0.06]">
          {stats.map(({ value, label }) => (
            <div key={label} className="text-center sm:px-8">
              <p className="text-2xl font-bold text-white tabular-nums">{value}</p>
              <p className="text-sm text-zinc-500 mt-0.5">{label}</p>
            </div>
          ))}
        </div>
        <p className="text-center text-xs text-zinc-600 mt-6">
          * These stats are for visual purposes and aren't real statistics of the app.
        </p>
      </div>
    </div>
  );
}

// ── Page ──────────────────────────────────────────────────────────────────

export const Landing = () => {
  const { user, loading } = useAuth();

  if (!loading && user) {
    return <Navigate to="/dashboard" replace />;
  }

  return (
    <div className="landing-root">
      <LandingNav />

      {/* ── Hero ──────────────────────────────────────────────────────── */}
      <section className="landing-hero">
        <div className="landing-gradient-glow" aria-hidden="true" />
        <div className="landing-gradient-glow-secondary" aria-hidden="true" />

        <div className="relative max-w-6xl mx-auto px-5 sm:px-8 pt-40 pb-28 sm:pt-48 sm:pb-36 text-center">
          {/* Badge */}
          <div className="landing-badge animate-fade-up">
            <span
              className="material-symbols-outlined text-violet-400"
              style={{ fontVariationSettings: "'FILL' 1", fontSize: '14px' }}
            >
              auto_awesome
            </span>
            <span>AI-powered spaced repetition</span>
          </div>

          {/* Headline */}
          <h1 className="landing-headline animate-fade-up" style={{ animationDelay: '60ms' }}>
            Master your material.
            <br />
            <span className="landing-headline-accent">Before it matters.</span>
          </h1>

          {/* Subheadline */}
          <p className="landing-subheadline animate-fade-up" style={{ animationDelay: '120ms' }}>
            Upload any document — PDFs, notes, textbooks, even audio.
            <br className="hidden sm:block" />
            StudyForesight generates flashcards, indexes your content, and becomes your AI tutor.
          </p>

          {/* CTAs */}
          <div className="flex items-center justify-center gap-3 flex-wrap animate-fade-up" style={{ animationDelay: '180ms' }}>
            <Link to="/register" className="landing-btn-primary landing-btn-lg">
              Get started free
              <span className="material-symbols-outlined" style={{ fontSize: '18px' }}>arrow_forward</span>
            </Link>
            <Link to="/login" className="landing-btn-ghost landing-btn-lg">
              Sign in
            </Link>
          </div>

          {/* Trust note */}
          <p className="landing-trust-note animate-fade-up" style={{ animationDelay: '240ms' }}>
            Free to start — no credit card required
          </p>
        </div>
      </section>

      {/* ── Social proof ──────────────────────────────────────────────── */}
      <SocialProofStrip />

      {/* ── Features ──────────────────────────────────────────────────── */}
      <section id="features" className="landing-section">
        <div className="max-w-6xl mx-auto px-5 sm:px-8">
          <div className="text-center mb-14">
            <p className="landing-eyebrow">Features</p>
            <h2 className="landing-section-title">Everything you need to learn faster</h2>
            <p className="landing-section-sub">
              StudyForesight combines AI, proven memory science, and a beautiful interface
              <br className="hidden sm:block" />
              to make studying genuinely effective.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
            <FeatureCard
              icon="auto_awesome"
              title="AI Flashcards"
              description="Upload any document. Get spaced-repetition flashcards generated instantly — no manual work."
              accentClass="landing-icon-violet"
            />
            <FeatureCard
              icon="chat_bubble"
              title="Chat with your docs"
              description="Ask questions about your notes, textbooks, or PDFs. Get cited answers powered by RAG."
              accentClass="landing-icon-teal"
            />
            <FeatureCard
              icon="psychology"
              title="Spaced Repetition"
              description="SM-2 algorithm schedules reviews at the perfect moment to maximise long-term retention."
              accentClass="landing-icon-amber"
            />
            <FeatureCard
              icon="folder_open"
              title="Multi-format support"
              description="PDF, DOCX, TXT, images, and audio. Every type of material becomes study-ready content."
              accentClass="landing-icon-rose"
            />
          </div>
        </div>
      </section>

      {/* ── How it works ──────────────────────────────────────────────── */}
      <section id="how-it-works" className="landing-section landing-section-alt">
        <div className="max-w-6xl mx-auto px-5 sm:px-8">
          <div className="text-center mb-14">
            <p className="landing-eyebrow">How it works</p>
            <h2 className="landing-section-title">From document to mastery in minutes</h2>
            <p className="landing-section-sub">
              Four simple steps — then StudyForesight handles the rest forever.
            </p>
          </div>

          <div className="max-w-2xl mx-auto space-y-6">
            <Step
              number={1}
              title="Upload a document"
              description="Drag and drop any PDF, Word doc, text file, image, or audio recording. StudyForesight accepts them all."
            />
            <Step
              number={2}
              title="AI generates flashcards and indexes your content"
              description="StudyForesight extracts key concepts, creates spaced-repetition flashcards, and builds a searchable vector index of your material."
            />
            <Step
              number={3}
              title="Study with flashcards or chat with your AI tutor"
              description="Review cards in the built-in SRS interface, or ask your AI tutor anything about the document — it cites the exact passage."
            />
            <Step
              number={4}
              title="Review on schedule — the algorithm handles the rest"
              description="The SM-2 algorithm tracks every review and resurfaces cards at precisely the right moment. You just show up."
            />
          </div>
        </div>
      </section>

      {/* ── Final CTA ─────────────────────────────────────────────────── */}
      <section className="landing-section">
        <div className="max-w-6xl mx-auto px-5 sm:px-8 text-center">
          <div className="landing-cta-card">
            <div className="landing-cta-glow" aria-hidden="true" />
            <div className="relative">
              <h2 className="landing-cta-title">
                Ready to study smarter?
              </h2>
              <p className="landing-cta-sub">
                Join thousands of students who have replaced passive re-reading with active, AI-assisted learning.
              </p>
              <div className="flex items-center justify-center gap-3 flex-wrap">
                <Link to="/register" className="landing-btn-primary landing-btn-lg">
                  Get started free
                  <span className="material-symbols-outlined" style={{ fontSize: '18px' }}>arrow_forward</span>
                </Link>
                <Link to="/login" className="landing-btn-ghost landing-btn-lg">
                  Sign in
                </Link>
              </div>
              <p className="landing-trust-note mt-4">
                Free to start — no credit card required
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* ── Footer ────────────────────────────────────────────────────── */}
      <footer className="landing-footer">
        <div className="max-w-6xl mx-auto px-5 sm:px-8 flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <div className="w-6 h-6 rounded-lg bg-violet-600 flex items-center justify-center">
              <span
                className="material-symbols-outlined text-white"
                style={{ fontVariationSettings: "'FILL' 1", fontSize: '13px' }}
              >
                lightbulb
              </span>
            </div>
            <span className="brand-wordmark text-sm text-zinc-400"><span className="brand-study">Study</span><span className="brand-foresight">Foresight</span></span>
          </div>
          <p className="text-sm text-zinc-600">
            &copy; {new Date().getFullYear()} StudyForesight. All rights reserved.
          </p>
          <div className="flex items-center gap-5">
            <Link to="/privacy" className="text-sm text-zinc-500 hover:text-zinc-300 transition-colors">
              Privacy
            </Link>
            <Link to="/terms" className="text-sm text-zinc-500 hover:text-zinc-300 transition-colors">
              Terms
            </Link>
            <Link to="/login" className="text-sm text-zinc-500 hover:text-zinc-300 transition-colors">
              Sign in
            </Link>
            <Link to="/register" className="text-sm text-zinc-500 hover:text-zinc-300 transition-colors">
              Sign up
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
};
