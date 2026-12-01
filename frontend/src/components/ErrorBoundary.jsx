import React from 'react';
import Button from './ui/Button';

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }

  componentDidCatch(error, errorInfo) {
    // In a real app, you would log this to Sentry or an internal logger
    console.error('ErrorBoundary caught an error:', error, errorInfo);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
          <div className="bg-white p-8 rounded-xl shadow-lg max-w-md w-full text-center border border-slate-200">
            <div className="text-5xl mb-4">🚨</div>
            <h1 className="text-2xl font-bold text-slate-800 mb-2">Application Error</h1>
            <p className="text-slate-500 mb-6 text-sm">
              The application encountered an unexpected error. Your data is safe.
            </p>
            <Button variant="primary" onClick={() => window.location.reload()}>
              Reload Application
            </Button>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}
