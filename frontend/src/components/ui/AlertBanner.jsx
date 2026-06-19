import React from 'react';
import { AlertCircle, Info, ShieldAlert } from 'lucide-react';
import './AlertBanner.css';

export const AlertBanner = ({ type = 'amber', title, children }) => {
  const icons = {
    amber: <AlertCircle size={20} className="alert-icon" />,
    alert: <ShieldAlert size={20} className="alert-icon" />,
    info: <Info size={20} className="alert-icon" />
  };

  return (
    <div className={`alert-banner alert-${type}`}>
      <div className="alert-icon-container">
        {icons[type] || icons.info}
      </div>
      <div className="alert-content">
        {title && <h4 className="alert-title">{title}</h4>}
        <div className="alert-body">{children}</div>
      </div>
    </div>
  );
};
