import React from 'react';
import './Input.css';

export const Input = ({ label, error, leadingIcon: LeadingIcon, className = '', ...props }) => {
  return (
    <div className={`input-container ${className}`}>
      {label && <label className="input-label">{label}</label>}
      <div className="input-wrapper" style={{ position: 'relative', width: '100%' }}>
        {LeadingIcon && (
          <div className="input-leading-icon" style={{
            position: 'absolute',
            left: 12,
            top: '50%',
            transform: 'translateY(-50%)',
            display: 'flex',
            alignItems: 'center',
            color: 'var(--color-text-muted)'
          }}>
            <LeadingIcon size={18} />
          </div>
        )}
        <input 
          className={`input-field ${error ? 'input-error' : ''}`}
          style={{ paddingLeft: LeadingIcon ? '38px' : undefined }}
          {...props}
        />
      </div>
      {error && <span className="input-error-msg">{error}</span>}
    </div>
  );
};
