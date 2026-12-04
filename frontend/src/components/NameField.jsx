// Medicine-name input with live suggestions from the medicine list.
// Picking a suggestion pins the exact product (brand_id), so there is nothing to guess later.
import { useEffect, useId, useRef, useState } from 'react'
import { api } from '../lib/api.js'

export default function NameField({ value, onChange, onPick, label, placeholder, invalid, autoFocus }) {
  const id = useId()
  const [items, setItems] = useState([])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  const typed = useRef(false)
  const input = useRef(null)

  useEffect(() => {
    const q = value.trim()
    if (!typed.current || q.length < 2) {
      setItems([])
      return
    }
    const ctrl = new AbortController()
    const timer = setTimeout(() => {
      api
        .search(q, ctrl.signal)
        .then((r) => {
          setItems(r.slice(0, 6))
          setActive(-1)
          // A slow answer must not reopen the list after the patient has moved on.
          setOpen(document.activeElement === input.current)
        })
        .catch(() => {})
    }, 160)
    return () => {
      clearTimeout(timer)
      ctrl.abort()
    }
  }, [value])

  const pick = (item) => {
    typed.current = false
    setOpen(false)
    setItems([])
    onPick(item)
  }

  const onKeyDown = (e) => {
    if (!open || !items.length) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActive((a) => (a + 1) % items.length)
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActive((a) => (a <= 0 ? items.length - 1 : a - 1))
    } else if (e.key === 'Enter' && active >= 0) {
      e.preventDefault()
      pick(items[active])
    } else if (e.key === 'Escape') {
      setOpen(false)
    }
  }

  const showList = open && items.length > 0
  return (
    <div className="field name-field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        ref={input}
        className="input lead"
        value={value}
        placeholder={placeholder}
        autoComplete="off"
        autoCapitalize="words"
        spellCheck={false}
        autoFocus={autoFocus}
        role="combobox"
        aria-expanded={showList}
        aria-controls={`${id}-list`}
        aria-autocomplete="list"
        aria-activedescendant={active >= 0 ? `${id}-${active}` : undefined}
        aria-invalid={invalid || undefined}
        onChange={(e) => {
          typed.current = true
          onChange(e.target.value)
        }}
        onKeyDown={onKeyDown}
        onBlur={() => setTimeout(() => setOpen(false), 120)}
        onFocus={() => items.length && setOpen(true)}
      />
      {showList && (
        <ul className="suggest" role="listbox" id={`${id}-list`}>
          {items.map((it, i) => (
            <li
              key={it.id}
              id={`${id}-${i}`}
              role="option"
              aria-selected={i === active}
              onPointerDown={(e) => {
                e.preventDefault()
                pick(it)
              }}
            >
              <span className="s-name">{it.name}</span>
              <span className="s-comp">{it.composition}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
