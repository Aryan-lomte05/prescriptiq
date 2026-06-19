import React from 'react';
import { AlertBanner } from './AlertBanner';
import './AllergyBanner.css';

export const AllergyBanner = ({ composition, sensitivity }) => {
  return (
    <div className="allergy-banner-wrapper">
      <AlertBanner type="amber">
        Contains <strong>{composition}</strong> which overlaps with your declared profile for <strong>{sensitivity}</strong>.
        <div style={{ marginTop: 6, fontSize: '0.825rem', opacity: 0.9 }}>
          Mention this to your pharmacist or note it for your next consultation.
        </div>
      </AlertBanner>
    </div>
  );
};
