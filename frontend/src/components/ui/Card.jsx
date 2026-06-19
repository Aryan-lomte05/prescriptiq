import React from 'react';
import './Card.css';

export const Card = ({ 
  children, 
  padding = 'md', 
  className = '', 
  onClick,
  variant,
  ...props 
}) => {
  const classes = [
    'card',
    `card-pad-${padding}`,
    onClick ? 'card-clickable' : '',
    variant ? `card-${variant}` : '',
    className
  ].filter(Boolean).join(' ');

  return (
    <div className={classes} onClick={onClick} {...props}>
      {children}
    </div>
  );
};
