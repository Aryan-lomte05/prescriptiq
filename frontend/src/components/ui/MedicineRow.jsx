import React from 'react';
import { ChevronRight } from 'lucide-react';
import { ConfidenceTag } from './ConfidenceTag';
import './MedicineRow.css';

export const MedicineRow = ({ 
  name, 
  composition, 
  confidenceLevel, 
  onClick, 
  rightElement 
}) => {
  return (
    <div className="medicine-row" onClick={onClick}>
      <div className="medicine-row-content">
        <h4 className="medicine-name">{name}</h4>
        {composition && <p className="medicine-composition">{composition}</p>}
        {confidenceLevel && (
          <div className="medicine-tags">
            <ConfidenceTag level={confidenceLevel} />
          </div>
        )}
      </div>
      <div className="medicine-row-action">
        {rightElement || <ChevronRight size={20} className="text-muted" />}
      </div>
    </div>
  );
};
