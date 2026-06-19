import React from 'react';
import { ExternalLink } from 'lucide-react';
import './SourceTag.css';

export const SourceTag = ({ source, date, url }) => {
  return (
    <a 
      href={url || '#'} 
      target="_blank" 
      rel="noopener noreferrer"
      className="source-tag"
    >
      <span className="source-name">{source}</span>
      {date && <span className="source-date">• {date}</span>}
      <ExternalLink size={12} className="source-icon" />
    </a>
  );
};
