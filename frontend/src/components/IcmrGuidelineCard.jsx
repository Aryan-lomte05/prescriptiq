import React, { useState, useRef } from 'react';
import './IcmrGuidelineCard.css';

/**
 * IcmrGuidelineCard
 *
 * Expandable co-prescription card displaying ICMR-NIN 2024 dietary
 * and lifestyle guidance for a single matched therapeutic drug class.
 *
 * Props:
 *   guideline {object} — a single IcmrGuideline object from the API response
 *
 * Design constraints:
 *   - Only uses existing CSS custom properties from index.css
 *   - No new third-party libraries
 *   - Vanilla CSS transitions for expand/collapse (no GSAP inside this sub-card)
 */
import { useTranslation } from '../lib/i18n';

export const IcmrGuidelineCard = ({ guideline }) => {
  const [isExpanded, setIsExpanded] = useState(false);
  const contentRef = useRef(null);
  const { t } = useTranslation();

  if (!guideline) return null;

  const { drug_class, title, summary, diet, lifestyle, icmr_reference, source, source_url, matched_medicine } = guideline;

  const toggle = () => setIsExpanded(prev => !prev);

  return (
    <div className={`icmr-card ${isExpanded ? 'icmr-card--expanded' : ''}`}>
      {/* Header — always visible */}
      <button
        className="icmr-card__header"
        onClick={toggle}
        aria-expanded={isExpanded}
        aria-controls={`icmr-content-${drug_class.replace(/\s+/g, '-')}`}
      >
        <div className="icmr-card__header-left">
          <div className="icmr-card__badge">{t('icmr.verified')}</div>
          <div className="icmr-card__title-block">
            <span className="icmr-card__drug-class">{drug_class}</span>
            <h4 className="icmr-card__title">{title}</h4>
          </div>
        </div>
        <span className="icmr-card__chevron" aria-hidden="true">
          {isExpanded ? '▲' : '▼'}
        </span>
      </button>

      {/* Expandable body */}
      <div
        id={`icmr-content-${drug_class.replace(/\s+/g, '-')}`}
        ref={contentRef}
        className="icmr-card__body"
        style={{ display: isExpanded ? 'block' : 'none' }}
      >
        {/* Summary */}
        <p className="icmr-card__summary">{summary}</p>

        {/* Triggered by badge */}
        {matched_medicine && (
          <div className="icmr-card__trigger">
            <span className="icmr-card__trigger-label">{t('icmr.triggeredBy')}</span>
            <span className="icmr-card__trigger-value">{matched_medicine}</span>
          </div>
        )}

        {/* Two-column: Diet + Lifestyle */}
        <div className="icmr-card__columns">
          {/* Left: Diet */}
          <section className="icmr-card__col">
            <h5 className="icmr-card__col-heading icmr-card__col-heading--diet">
              {t('icmr.dietaryGuidance')}
            </h5>

            {diet?.recommended?.length > 0 && (
              <div className="icmr-card__list-group">
                <div className="icmr-card__list-label icmr-card__list-label--recommend">{t('icmr.recommended')}</div>
                <ul className="icmr-card__list">
                  {diet.recommended.map((item, i) => (
                    <li key={i} className="icmr-card__list-item icmr-card__list-item--check">
                      <span className="icmr-card__list-icon icmr-card__list-icon--check" aria-hidden="true">✓</span>
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {diet?.avoid?.length > 0 && (
              <div className="icmr-card__list-group">
                <div className="icmr-card__list-label icmr-card__list-label--avoid">{t('icmr.avoidLimit')}</div>
                <ul className="icmr-card__list">
                  {diet.avoid.map((item, i) => (
                    <li key={i} className="icmr-card__list-item icmr-card__list-item--cross">
                      <span className="icmr-card__list-icon icmr-card__list-icon--cross" aria-hidden="true">✕</span>
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {diet?.meal_timing && (
              <div className="icmr-card__timing">
                <span className="icmr-card__timing-icon" aria-hidden="true">⏰</span>
                <span className="icmr-card__timing-text">{diet.meal_timing}</span>
              </div>
            )}
          </section>

          {/* Right: Lifestyle */}
          <section className="icmr-card__col">
            <h5 className="icmr-card__col-heading icmr-card__col-heading--lifestyle">
              {t('icmr.lifestyleGuidance')}
            </h5>

            <div className="icmr-card__lifestyle-list">
              {lifestyle?.exercise && (
                <div className="icmr-card__lifestyle-item">
                  <div className="icmr-card__lifestyle-icon" aria-hidden="true">🏃</div>
                  <div>
                    <div className="icmr-card__lifestyle-label">{t('icmr.exercise')}</div>
                    <div className="icmr-card__lifestyle-text">{lifestyle.exercise}</div>
                  </div>
                </div>
              )}
              {lifestyle?.sleep && (
                <div className="icmr-card__lifestyle-item">
                  <div className="icmr-card__lifestyle-icon" aria-hidden="true">🌙</div>
                  <div>
                    <div className="icmr-card__lifestyle-label">{t('icmr.sleep')}</div>
                    <div className="icmr-card__lifestyle-text">{lifestyle.sleep}</div>
                  </div>
                </div>
              )}
              {lifestyle?.stress && (
                <div className="icmr-card__lifestyle-item">
                  <div className="icmr-card__lifestyle-icon" aria-hidden="true">🧘</div>
                  <div>
                    <div className="icmr-card__lifestyle-label">{t('icmr.stress')}</div>
                    <div className="icmr-card__lifestyle-text">{lifestyle.stress}</div>
                  </div>
                </div>
              )}
            </div>
          </section>
        </div>

        {/* Footer: source citation */}
        <footer className="icmr-card__footer">
          <div className="icmr-card__reference">{icmr_reference}</div>
          <a
            href={source_url}
            target="_blank"
            rel="noopener noreferrer"
            className="icmr-card__source-link"
          >
            {source} ↗
          </a>
        </footer>
      </div>
    </div>
  );
};
