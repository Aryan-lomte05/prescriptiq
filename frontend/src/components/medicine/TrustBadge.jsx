import React, { useState, useRef } from 'react';
import { CheckCircle2, ChevronDown, ChevronUp, ShieldCheck } from 'lucide-react';
import gsap from 'gsap';
import { useTranslation } from '../../lib/i18n';
import './TrustBadge.css';

export const TrustBadge = ({ trustBadge }) => {
  const [isOpen, setIsOpen] = useState(false);
  const contentRef = useRef(null);
  const { t } = useTranslation();

  // Clean early return if prop is null
  if (!trustBadge) return null;

  const {
    cdsco_be_status,
    manufacturer_certification_basis,
    trust_copy,
    source,
    version
  } = trustBadge;

  const toggle = (e) => {
    e.stopPropagation();
    if (!isOpen) {
      setIsOpen(true);
      setTimeout(() => {
        gsap.fromTo(contentRef.current,
          { height: 0, opacity: 0 },
          { height: 'auto', opacity: 1, duration: 0.3, ease: 'power2.out' }
        );
      }, 0);
    } else {
      gsap.to(contentRef.current, {
        height: 0,
        opacity: 0,
        duration: 0.25,
        ease: 'power2.in',
        onComplete: () => setIsOpen(false)
      });
    }
  };

  return (
    <div className="trust-badge-wrapper">
      <button 
        className="trust-badge-trigger-btn"
        onClick={toggle}
        aria-expanded={isOpen}
        aria-label={t('trust.certAria')}
      >
        <span className="trust-badge-pill">
          <CheckCircle2 size={13} className="trust-badge-icon" />
          <span className="trust-badge-text">{t('trust.certified')}</span>
          {isOpen ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
        </span>
      </button>

      {isOpen && (
        <div ref={contentRef} className="trust-badge-disclosure">
          <div className="trust-badge-content">
            <div className="trust-badge-row">
              <ShieldCheck size={16} className="trust-badge-row-icon" />
              <p className="trust-badge-copy">{trust_copy}</p>
            </div>
            
            <div className="trust-badge-details">
              <div className="trust-badge-detail-item">
                <span className="trust-badge-label">{t('trust.cdscoStatus')}</span>
                <span className="trust-badge-value">{cdsco_be_status || t('trust.exemptVerified')}</span>
              </div>
              
              {manufacturer_certification_basis && (
                <div className="trust-badge-detail-item">
                  <span className="trust-badge-label">{t('trust.certBasis')}</span>
                  <span className="trust-badge-value">{manufacturer_certification_basis}</span>
                </div>
              )}
              
              <div className="trust-badge-detail-item">
                <span className="trust-badge-label">{t('trust.source')}</span>
                <span className="trust-badge-value">{source} v{version}</span>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
