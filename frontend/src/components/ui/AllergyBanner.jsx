import React from 'react';
import { useTranslation } from '../../lib/i18n';
import { AlertBanner } from './AlertBanner';
import './AllergyBanner.css';

export const AllergyBanner = ({ composition, sensitivity }) => {
  const { t } = useTranslation();

  return (
    <div className="allergy-banner-wrapper">
      <AlertBanner type="amber">
        <span dangerouslySetInnerHTML={{ __html: t('ui.allergyBannerMain', { composition: `<strong>${composition}</strong>`, sensitivity: `<strong>${sensitivity}</strong>` }) }} />
        <div style={{ marginTop: 6, fontSize: '0.825rem', opacity: 0.9 }}>
          {t('ui.allergyBannerNote')}
        </div>
      </AlertBanner>
    </div>
  );
};
