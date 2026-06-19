import React, { useState, useRef, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import gsap from 'gsap';
import { Button } from '../components/ui/Button';
import { useAppState } from '../hooks/useAppState';
import './OnboardingScreen.css';

const slides = [
  {
    title: 'Your prescription, explained',
    content: 'Scan your prescription after your consultation. We\'ll tell you what\'s in it, what it costs, and where to find affordable alternatives.',
    svg: (
      <svg viewBox="0 0 200 200" className="onboarding-svg">
        <circle cx="100" cy="100" r="80" fill="var(--color-primary-light)" />
        <rect x="65" y="45" width="70" height="95" rx="6" fill="var(--color-surface)" stroke="var(--color-primary)" strokeWidth="4"/>
        <line x1="80" y1="65" x2="120" y2="65" stroke="var(--color-primary)" strokeWidth="3" strokeLinecap="round"/>
        <line x1="80" y1="80" x2="110" y2="80" stroke="var(--color-primary)" strokeWidth="3" strokeLinecap="round"/>
        <line x1="80" y1="95" x2="120" y2="95" stroke="var(--color-primary)" strokeWidth="3" strokeLinecap="round"/>
        <line x1="80" y1="110" x2="100" y2="110" stroke="var(--color-primary)" strokeWidth="3" strokeLinecap="round"/>
        <circle cx="120" cy="120" r="22" fill="var(--color-surface)" stroke="var(--color-amber)" strokeWidth="4" />
        <line x1="135" y1="135" x2="155" y2="155" stroke="var(--color-amber)" strokeWidth="5" strokeLinecap="round" />
      </svg>
    )
  },
  {
    title: 'Save thousands a year',
    content: 'Government-listed generic equivalents exist for most branded medicines. We\'ll show you the difference.',
    svg: (
      <svg viewBox="0 0 200 200" className="onboarding-svg">
        <circle cx="100" cy="100" r="80" fill="var(--color-amber-light)" />
        <g transform="rotate(-15 100 100) translate(-25, -10)">
          <rect x="40" y="60" width="55" height="90" rx="8" fill="var(--color-surface)" stroke="var(--color-text-muted)" strokeWidth="3"/>
          <circle cx="67" cy="72" r="4" fill="var(--color-text-muted)"/>
          <text x="67" y="115" fontSize="24" fontWeight="bold" fontFamily="var(--font-body)" fill="var(--color-text-muted)" textAnchor="middle">₹₹</text>
        </g>
        <g transform="rotate(15 100 100) translate(15, -10)">
          <rect x="75" y="55" width="55" height="90" rx="8" fill="var(--color-surface)" stroke="var(--color-primary)" strokeWidth="4"/>
          <circle cx="102" cy="67" r="4" fill="var(--color-primary)"/>
          <text x="102" y="110" fontSize="26" fontWeight="bold" fontFamily="var(--font-body)" fill="var(--color-amber)" textAnchor="middle">₹</text>
        </g>
      </svg>
    )
  },
  {
    title: 'Your data, your device',
    content: 'Your health profile never leaves your phone unless you choose to share it.',
    svg: (
      <svg viewBox="0 0 200 200" className="onboarding-svg">
        <circle cx="100" cy="100" r="80" fill="var(--color-primary-light)" />
        <path d="M60 50 C60 50 100 40 100 40 C100 40 140 50 140 50 C140 85 130 135 100 155 C70 135 60 85 60 50 Z" fill="var(--color-surface)" stroke="var(--color-primary)" strokeWidth="4" strokeLinejoin="round"/>
        <circle cx="100" cy="85" r="16" fill="var(--color-amber)"/>
        <path d="M76 125 C76 110 88 105 100 105 C112 105 124 110 124 125 Z" fill="var(--color-amber)"/>
      </svg>
    )
  }
];

export const OnboardingScreen = () => {
  const [currentSlide, setCurrentSlide] = useState(0);
  const slideRef = useRef(null);
  const navigate = useNavigate();
  const { completeOnboarding } = useAppState();

  useEffect(() => {
    gsap.fromTo(slideRef.current, 
      { opacity: 0, x: 40 }, 
      { opacity: 1, x: 0, duration: 0.45, ease: 'power3.out' }
    );
  }, [currentSlide]);

  const handleNext = async () => {
    if (currentSlide < slides.length - 1) {
      setCurrentSlide(s => s + 1);
    } else {
      await completeOnboarding();
      navigate('/profile'); // Route to health profile setup on completion per spec
    }
  };

  const handleSkip = async () => {
    await completeOnboarding();
    navigate('/home'); // Skip routes to home dashboard per spec
  };

  const handleDotClick = (idx) => {
    setCurrentSlide(idx);
  };

  return (
    <div className="onboarding-screen">
      <div className="onboarding-header">
        <button className="skip-btn" onClick={handleSkip}>Skip</button>
      </div>
      
      <div className="onboarding-content" ref={slideRef}>
        <div className="onboarding-illustration">
          {slides[currentSlide].svg}
        </div>
        <h1 className="font-display onboarding-title">{slides[currentSlide].title}</h1>
        <p className="onboarding-text">{slides[currentSlide].content}</p>
      </div>

      <div className="onboarding-footer">
        <div className="pagination-dots">
          {slides.map((_, i) => (
            <div 
              key={i} 
              className={`dot ${i === currentSlide ? 'active' : ''}`}
              onClick={() => handleDotClick(i)}
              style={{ cursor: 'pointer' }}
              role="button"
              aria-label={`Go to slide ${i + 1}`}
            />
          ))}
        </div>
        
        {currentSlide === slides.length - 1 && (
          <div className="disclaimer-beat">
            <strong>What we don\'t do:</strong> Diagnose, prescribe, or substitute. Always consult your doctor.
          </div>
        )}

        <Button fullWidth size="lg" onClick={handleNext}>
          {currentSlide === slides.length - 1 ? "Let's start" : 'Continue'}
        </Button>
      </div>
    </div>
  );
};
