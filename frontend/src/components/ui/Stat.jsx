import Skeleton from './Skeleton.jsx'

// One labelled number. `size`: md (for text values) | lg (default) | xl.
// `hint` is the small line under the value. While `loading`, skeletons stand in for value and hint.
export default function Stat({ label, value, hint, size = 'lg', loading = false }) {
  return (
    <div className="stat">
      <div className="stat__label">{label}</div>
      <div className={`stat__value stat__value--${size}`}>
        {loading ? <Skeleton width="55%" height={20} /> : value}
      </div>
      <div className="stat__hint">{loading ? <Skeleton width="40%" height={12} /> : hint}</div>
    </div>
  )
}