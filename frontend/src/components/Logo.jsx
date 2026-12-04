// The mark: a blister strip with one pocket taken — the medicine you're asking about.
export default function Logo(props) {
  return (
    <svg viewBox="0 0 64 64" aria-hidden="true" {...props}>
      <rect width="64" height="64" rx="15" fill="#0B6E73" />
      <rect x="11" y="17" width="42" height="30" rx="6" fill="#EEF1F4" />
      <g fill="#C4CDD8">
        <circle cx="21" cy="26" r="4.6" />
        <circle cx="32" cy="26" r="4.6" />
        <circle cx="43" cy="26" r="4.6" />
        <circle cx="21" cy="38" r="4.6" />
        <circle cx="32" cy="38" r="4.6" />
      </g>
      <circle cx="43" cy="38" r="4.6" fill="#10233F" />
    </svg>
  )
}
