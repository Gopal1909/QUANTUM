import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import React from 'react';
import App from './App';

describe('QUANTUM Institutional Dashboard Frontend', () => {
  it('renders persistent navigation and paper trading boundary banner', () => {
    render(<App />);
    expect(screen.getByText('QUANTUM')).toBeDefined();
    expect(screen.getByText('LOCAL PAPER BROKER ONLY')).toBeDefined();
    expect(screen.getByText('KILL SWITCH')).toBeDefined();
  });

  it('renders all core navigation sections', () => {
    render(<App />);
    expect(screen.getAllByText('Overview').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Market Monitor').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Strategy Lab').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Paper Terminal').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Research Hub').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Backtesting').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Portfolio & Risk').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Options Analytics').length).toBeGreaterThan(0);
  });
});
