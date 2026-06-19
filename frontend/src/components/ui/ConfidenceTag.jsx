import React from 'react';
import { CheckCircle2, Search, AlertCircle } from 'lucide-react';
import { useTranslation } from '../../lib/i18n';
import './ConfidenceTag.css';

export const ConfidenceTag = ({ level }) => {
  const { t } = useTranslation();
  
  const config = {
    HIGH: { icon: CheckCircle2, text: t('ui.confidenceHigh'), variant: 'success' },
    MEDIUM: { icon: Search, text: t('ui.confidenceMedium'), variant: 'primary' },
    LOW: { icon: AlertCircle, text: t('ui.confidenceLow'), variant: 'amber' }
  };

  const current = config[level] || config.LOW;
  const Icon = current.icon;

  return (
    <div className={`confidence-tag confidence-${current.variant}`}>
      <Icon size={14} />
      <span>{current.text}</span>
    </div>
  );
};
