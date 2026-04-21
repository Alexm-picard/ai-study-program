import { Navigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { RetroNav } from '../features/landing/Nav';
import { Hero } from '../features/landing/Hero';
import { HowItWorks } from '../features/landing/HowItWorks';
import { Features } from '../features/landing/Features';
import { ChatPreviewSection } from '../features/landing/ChatPreview';
import { BottomCTASection } from '../features/landing/CTA';
import { RetroFooter } from '../features/landing/Footer';
import { C } from '../features/shared/retroTokens';

export const Landing = () => {
  const { user, loading } = useAuth();

  if (!loading && user) {
    return <Navigate to="/dashboard" replace />;
  }

  return (
    <div style={{ fontFamily: "'Patrick Hand', cursive", color: C.ink, minHeight: '100vh' }}>
      <RetroNav />
      <Hero />
      <HowItWorks />
      <Features />
      <ChatPreviewSection />
      <BottomCTASection />
      <RetroFooter />
    </div>
  );
};
