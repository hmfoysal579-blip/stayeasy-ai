import Button from './Button';

export default function ErrorState({ message, onRetry, title = 'Something went wrong' }) {
  return (
    <div className="flex flex-col items-center justify-center p-12 bg-red-50 border border-red-200 rounded-xl text-center">
      <div className="text-4xl mb-4">⚠️</div>
      <h3 className="text-lg font-bold text-red-800 mb-2">{title}</h3>
      <p className="text-sm text-red-600 mb-6 max-w-md">{message || 'An unexpected error occurred.'}</p>
      {onRetry && (
        <Button variant="danger" size="sm" onClick={onRetry}>
          Try Again
        </Button>
      )}
    </div>
  );
}
