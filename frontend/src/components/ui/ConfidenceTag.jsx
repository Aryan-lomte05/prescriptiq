import React from 'react';
import { CheckCircle2, Search, AlertCircle } from 'lucide-react';
import './ConfidenceTag.css';

export const ConfidenceTag = ({ level }) => {
  const config = {
    HIGH: { icon: CheckCircle2, text: 'Matched to public database', variant: 'success' },
    MEDIUM: { icon: Search, text: 'Approximate match — please verify', variant: 'primary' },
    LOW: { icon: AlertCircle, text: 'Not found in current dataset — manual entry suggested', variant: 'amber' }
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
