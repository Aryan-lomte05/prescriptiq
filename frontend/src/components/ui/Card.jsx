import React from 'react';
import './Card.css';

export const Card = ({ 
  children, 
  padding = 'md', 
  className = '', 
  onClick,
  variant,
  shadow = true,
  ...props 
}) => {
  const classes = [
    'card',
    shadow ? 'card-shadow' : 'card-no-shadow',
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
