import React, { useState, useRef, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import gsap from 'gsap';
import { Button } from '../components/ui/Button';
import { useAppState } from '../hooks/useAppState';
import './OnboardingScreen.css';

const slides = [
  {
    title: 'Your prescription, explained.',
    content: 'Understand what you are taking. We map your medicines to public databases so you know exactly what is in them.',
    svg: (
      <svg viewBox="0 0 200 200" className="onboarding-svg">
        <circle cx="100" cy="100" r="80" fill="var(--color-primary-light)" />
        <rect x="70" y="60" width="60" height="80" rx="4" fill="var(--color-surface)" stroke="var(--color-primary)" strokeWidth="4"/>
        <line x1="85" y1="80" x2="115" y2="80" stroke="var(--color-primary)" strokeWidth="4" strokeLinecap="round"/>
        <line x1="85" y1="100" x2="115" y2="100" stroke="var(--color-primary)" strokeWidth="4" strokeLinecap="round"/>
        <circle cx="100" cy="120" r="15" fill="var(--color-amber)"/>
      </svg>
    )
  },
  {
    title: 'Save thousands a year.',
    content: 'Discover equivalent Jan Aushadhi generic medicines and compare them instantly against NPPA ceiling prices.',
    svg: (
      <svg viewBox="0 0 200 200" className="onboarding-svg">
        <circle cx="100" cy="100" r="80" fill="var(--color-amber-light)" />
        <path d="M60 140 L100 60 L140 140 Z" fill="var(--color-surface)" stroke="var(--color-amber)" strokeWidth="4" strokeLinejoin="round"/>
        <circle cx="100" cy="110" r="12" fill="var(--color-amber)"/>
      </svg>
    )
  },
  {
    title: 'Your data, your device.',
    content: 'We only surface public information. PrescriptIQ is not a diagnostic tool and does not provide clinical recommendations.',
    svg: (
      <svg viewBox="0 0 200 200" className="onboarding-svg">
        <circle cx="100" cy="100" r="80" fill="var(--color-primary-light)" />
        <rect x="60" y="80" width="80" height="60" rx="8" fill="var(--color-surface)" stroke="var(--color-primary)" strokeWidth="4"/>
        <path d="M70 80 V60 A30 30 0 0 1 130 60 V80" fill="none" stroke="var(--color-primary)" strokeWidth="4" strokeLinecap="round"/>
        <circle cx="100" cy="110" r="8" fill="var(--color-primary)"/>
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
      { opacity: 0, x: 20 }, 
      { opacity: 1, x: 0, duration: 0.4, ease: 'power2.out' }
    );
  }, [currentSlide]);

  const handleNext = async () => {
    if (currentSlide < slides.length - 1) {
      setCurrentSlide(s => s + 1);
    } else {
      await completeOnboarding();
      navigate('/home');
    }
  };

  const handleSkip = async () => {
    await completeOnboarding();
    navigate('/home');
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
            <div key={i} className={`dot ${i === currentSlide ? 'active' : ''}`} />
          ))}
        </div>
        
        {currentSlide === slides.length - 1 && (
          <div className="disclaimer-beat">
            <strong>What we don't do:</strong> Diagnose, prescribe, or substitute. Always consult your doctor.
          </div>
        )}

        <Button fullWidth size="lg" onClick={handleNext}>
          {currentSlide === slides.length - 1 ? 'Get Started' : 'Continue'}
        </Button>
      </div>
    </div>
  );
};
