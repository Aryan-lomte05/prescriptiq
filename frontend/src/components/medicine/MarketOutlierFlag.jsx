import React, { useState, useRef } from 'react';
import { AlertTriangle, ChevronDown, ChevronUp, Info } from 'lucide-react';
import gsap from 'gsap';
import './MarketOutlierFlag.css';

export const MarketOutlierFlag = ({ marketContext }) => {
  const [isOpen, setIsOpen] = useState(false);
  const contentRef = useRef(null);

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
    return new Intl.NumberFormat('en-IN', {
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
        aria-label={`Market price warning: ${price_ratio}x typical price`}
      >
        <span className="market-outlier-pill">
          <AlertTriangle size={13} className="market-outlier-icon" />
          <span className="market-outlier-pill-text">{price_ratio}x typical price</span>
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
                  <span className="market-outlier-metric-label">This Brand's Price</span>
                  <span className="market-outlier-metric-value">{formatCurrency(prescribed_price)}</span>
                </div>
                <div className="market-outlier-metric-item">
                  <span className="market-outlier-metric-label">Typical Price</span>
                  <span className="market-outlier-metric-value">{formatCurrency(weighted_average_price)}</span>
                </div>
                <div className="market-outlier-metric-item">
                  <span className="market-outlier-metric-label">Median Price</span>
                  <span className="market-outlier-metric-value">{formatCurrency(median_price)}</span>
                </div>
              </div>
              
              <div className="market-outlier-detail-item">
                <span className="market-outlier-label">Sample Brands ({sample_size} compared):</span>
                <span className="market-outlier-value">
                  {sample_brands && sample_brands.length > 0 ? sample_brands.join(', ') : 'None listed'}
                </span>
              </div>
              
              <div className="market-outlier-detail-item">
                <span className="market-outlier-label">Methodology:</span>
                <span className="market-outlier-value">{methodology_note}</span>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
