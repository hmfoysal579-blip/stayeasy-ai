export default function EmptyState({ title, description, action }) {
  return (
    <div className="flex flex-col items-center justify-center p-16 text-center bg-slate-50 border border-slate-200 border-dashed rounded-xl">
      <div className="text-4xl mb-4 text-slate-300">📂</div>
      <h3 className="text-lg font-bold text-slate-800 mb-2">{title || 'No data found'}</h3>
      <p className="text-sm text-slate-500 max-w-md mb-6">{description || 'There is nothing to display here right now.'}</p>
      {action && <div>{action}</div>}
    </div>
  );
}
