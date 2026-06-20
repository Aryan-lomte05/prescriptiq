import React, { useState, useRef } from 'react';
import { AlertTriangle, ChevronDown, ChevronUp, CheckCircle2, AlertCircle, Info } from 'lucide-react';
import gsap from 'gsap';
import { useTranslation } from '../../lib/i18n';
import './InteractionSummary.css';

export const InteractionSummary = ({ interactionCheck }) => {
  const [isOpen, setIsOpen] = useState(false);
  const contentRef = useRef(null);
  const { t } = useTranslation();

  // If interactionCheck is null completely, render nothing or fall back gracefully
  if (!interactionCheck) return null;

  const {
    checked_pairs,
    interactions_found = [],
    unresolved_salts = [],
    data_tier,
    methodology_note
  } = interactionCheck;

  const toggle = (e) => {
    e.stopPropagation();
    if (!isOpen) {
      setIsOpen(true);
      setTimeout(() => {
        gsap.fromTo(contentRef.current,
          { height: 0, opacity: 0 },
          { height: 'auto', opacity: 1, duration: 0.35, ease: 'power2.out' }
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

  // Determine highest severity if interactions exist
  const getHighestSeverity = () => {
    if (interactions_found.length === 0) return 'minor';
    const severities = interactions_found.map(i => i.severity.toLowerCase());
    if (severities.includes('major')) return 'major';
    if (severities.includes('moderate')) return 'moderate';
    return 'minor';
  };

  const highestSeverity = getHighestSeverity();

  // All-clear / neutral state logic
  if (interactions_found.length === 0) {
    const isMixedOrPartial = unresolved_salts.length > 0;
    
    if (isMixedOrPartial) {
      return (
        <div className="interaction-all-clear-wrapper">
          <div className="interaction-all-clear-container" style={{ borderStyle: 'solid' }}>
            <div className="interaction-partial-left">
              <Info size={16} />
              <span className="interaction-all-clear-text">
                {t('interaction.partialClearText', { checked: checked_pairs, unresolved: unresolved_salts.length })}
              </span>
            </div>
            <button 
              className="interaction-all-clear-methodology-btn"
              onClick={toggle}
              aria-expanded={isOpen}
              aria-label={t('interaction.methodologyAria')}
            >
              {isOpen ? t('interaction.hideInfo') : t('interaction.viewInfo')}
            </button>
          </div>
          {isOpen && (
            <div ref={contentRef} className="interaction-all-clear-disclosure">
              {methodology_note}
            </div>
          )}
        </div>
      );
    }

    return (
      <div className="interaction-all-clear-wrapper">
        <div className="interaction-all-clear-container">
          <div className="interaction-all-clear-left">
            <CheckCircle2 size={16} />
            <span className="interaction-all-clear-text">
              {t('interaction.allClearText', { count: checked_pairs })}
            </span>
          </div>
          <button 
            className="interaction-all-clear-methodology-btn"
            onClick={toggle}
            aria-expanded={isOpen}
            aria-label={t('interaction.methodologyAria')}
          >
            {isOpen ? t('interaction.hideInfo') : t('interaction.viewInfo')}
          </button>
        </div>
        {isOpen && (
          <div ref={contentRef} className="interaction-all-clear-disclosure">
            {methodology_note}
          </div>
        )}
      </div>
    );
  }

  // Flagged State (interactions found)
  return (
    <div className="interaction-summary-wrapper">
      <button 
        className="interaction-summary-trigger-btn"
        onClick={toggle}
        aria-expanded={isOpen}
        aria-label={t('interaction.alertAria', { count: interactions_found.length })}
      >
        <div className="interaction-summary-pill-area">
          <span className={`interaction-summary-badge severity-${highestSeverity}`}>
            <AlertTriangle size={13} />
            <span>{t('interaction.severities.' + highestSeverity)}</span>
          </span>
          <span className="interaction-summary-label">
            {t('interaction.possibleInteractions', { count: interactions_found.length, plural: interactions_found.length > 1 ? 's' : '' })}
          </span>
        </div>
        {isOpen ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
      </button>

      {isOpen && (
        <div ref={contentRef} className="interaction-summary-disclosure">
          <div className="interaction-summary-content">
            <div className="interaction-list">
              {interactions_found.map((item, idx) => (
                <div key={idx} className="interaction-item">
                  <div className="interaction-item-header">
                    <span className="interaction-salts">
                      {item.salt_a} + {item.salt_b}
                    </span>
                    <span className={`interaction-summary-badge severity-${item.severity.toLowerCase()}`}>
                      {t('interaction.severities.' + item.severity.toLowerCase())}
                    </span>
                  </div>
                  
                  <p className="interaction-description">
                    {item.description}
                  </p>
                  
                  <div className="interaction-source-row">
                    <span className="interaction-source">{t('interaction.source', { source: item.source })}</span>
                    <span className={`interaction-tier-badge ${item.data_tier === 'live_rxnorm' ? 'tier-live' : 'tier-offline'}`}>
                      {item.data_tier === 'live_rxnorm' ? t('interaction.liveCheck') : t('interaction.offlineCheck')}
                    </span>
                  </div>
                </div>
              ))}
            </div>

            <div className="interaction-summary-methodology">
              <Info size={14} className="interaction-summary-methodology-icon" />
              <div>
                <strong>{t('interaction.methodologyTitle')}</strong> {methodology_note}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
