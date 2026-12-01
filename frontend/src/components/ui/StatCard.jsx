export default function StatCard({ label, value, icon, trend, color = 'brand' }) {
  const borderColors = {
    brand: 'border-l-[#0284c7]',
    green: 'border-l-green-500',
    red: 'border-l-red-500',
    amber: 'border-l-amber-500',
    purple: 'border-l-purple-500'
  };
  
  return (
    <div className={`bg-white p-5 rounded-xl border border-slate-200 shadow-sm border-l-4 ${borderColors[color]}`}>
      <div className="flex justify-between items-start">
        <div>
          <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">{label}</p>
          <h3 className="text-2xl font-bold text-slate-800">{value}</h3>
        </div>
        {icon && <div className="text-2xl opacity-80">{icon}</div>}
      </div>
      {trend && (
        <p className="text-xs mt-2 text-slate-500">{trend}</p>
      )}
    </div>
  )
}
