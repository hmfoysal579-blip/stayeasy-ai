export default function LoadingSpinner({ text = 'Loading...', fullPage = false }) {
  const content = (
    <div className="flex flex-col items-center justify-center p-12 text-slate-500 gap-4">
      <div className="w-8 h-8 border-4 border-slate-200 border-t-[#0284c7] rounded-full animate-spin"></div>
      {text && <p className="text-sm font-medium animate-pulse">{text}</p>}
    </div>
  );

  if (fullPage) {
    return <div className="min-h-[60vh] flex items-center justify-center">{content}</div>;
  }
  return content;
}
