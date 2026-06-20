import React, { useState, useRef } from 'react';
import { AlertTriangle, ChevronDown, ChevronUp, Info } from 'lucide-react';
import gsap from 'gsap';
import { useTranslation } from '../../lib/i18n';
import './MarketOutlierFlag.css';

export const MarketOutlierFlag = ({ marketContext }) => {
  const [isOpen, setIsOpen] = useState(false);
  const contentRef = useRef(null);
  const { lang, t, localeStr } = useTranslation();

  // Early return if null or not an outlier
  if (!marketContext || !marketContext.is_outlier) return null;

  const {
    weighted_average_price,
    median_price,
    sample_size,
    prescribed_price,
    price_ratio,
    context_copy,
    methodology_note,
    sample_brands
  } = marketContext;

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

  const formatCurrency = (val) => {
    return new Intl.NumberFormat(localeStr, {
      style: 'currency',
      currency: 'INR',
      minimumFractionDigits: 2,
      maximumFractionDigits: 2
    }).format(val);
  };

  return (
    <div className="market-outlier-wrapper">
      <button 
        className="market-outlier-trigger-btn"
        onClick={toggle}
        aria-expanded={isOpen}
        aria-label={t('market.alertAria', { ratio: price_ratio })}
      >
        <span className="market-outlier-pill">
          <AlertTriangle size={13} className="market-outlier-icon" />
          <span className="market-outlier-pill-text">{t('market.typicalPriceLabel', { ratio: price_ratio })}</span>
          {isOpen ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
        </span>
      </button>

      {isOpen && (
        <div ref={contentRef} className="market-outlier-disclosure">
          <div className="market-outlier-content">
            <div className="market-outlier-row">
              <Info size={16} className="market-outlier-row-icon" />
              <p className="market-outlier-copy">{context_copy}</p>
            </div>
            
            <div className="market-outlier-details">
              <div className="market-outlier-metrics">
                <div className="market-outlier-metric-item">
                  <span className="market-outlier-metric-label">{t('market.brandPrice')}</span>
                  <span className="market-outlier-metric-value">{formatCurrency(prescribed_price)}</span>
                </div>
                <div className="market-outlier-metric-item">
                  <span className="market-outlier-metric-label">{t('market.typicalPrice')}</span>
                  <span className="market-outlier-metric-value">{formatCurrency(weighted_average_price)}</span>
                </div>
                <div className="market-outlier-metric-item">
                  <span className="market-outlier-metric-label">{t('market.medianPrice')}</span>
                  <span className="market-outlier-metric-value">{formatCurrency(median_price)}</span>
                </div>
              </div>
              
              <div className="market-outlier-detail-item">
                <span className="market-outlier-label">{t('market.sampleBrands', { count: sample_size })}</span>
                <span className="market-outlier-value">
                  {sample_brands && sample_brands.length > 0 ? sample_brands.join(', ') : t('market.noneListed')}
                </span>
              </div>
              
              <div className="market-outlier-detail-item">
                <span className="market-outlier-label">{t('market.methodology')}</span>
                <span className="market-outlier-value">{methodology_note}</span>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
