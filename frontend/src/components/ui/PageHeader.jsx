export default function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="flex items-start justify-between border-b border-slate-200 pb-4 mb-6 gap-4 flex-wrap">
      <div>
        <h1 className="ui-page-title">{title}</h1>
        {subtitle && <p className="ui-page-subtitle">{subtitle}</p>}
      </div>
      {actions && (
        <div className="flex gap-2 items-center">
          {actions}
        </div>
      )}
    </div>
  )
}
