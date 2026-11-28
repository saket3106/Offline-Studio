import React, { Children, isValidElement, useId, useState } from "react";
import { Select } from "@base-ui/react/select";
import { Menu } from "@base-ui/react/menu";
import { readUI } from "./uiState.js";

export function SlidingTabs({ label, value, options, onChange, className = "" }) {
  function navigate(event, index) {
    const last = options.length - 1;
    const targets = {
      ArrowLeft: index === 0 ? last : index - 1,
      ArrowRight: index === last ? 0 : index + 1,
      Home: 0,
      End: last,
    };
    if (!Object.hasOwn(targets, event.key)) return;
    event.preventDefault();
    const next = targets[event.key];
    event.currentTarget.parentElement.querySelectorAll('[role="tab"]')[next].focus();
    onChange(options[next][0]);
  }
  return <div className={"sliding-tabs " + className} role="tablist" aria-label={label}>
    {options.map(([id, text], index) => <button key={id} type="button" role="tab"
      aria-selected={value === id} tabIndex={value === id ? 0 : -1}
      onKeyDown={event => navigate(event, index)} onClick={() => onChange(id)}>{text}</button>)}
  </div>;
}

/** Roving arrow-key navigation for a tablist: put it on the role="tablist" element. */
export function tabListKeyDown(event) {
  const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
  if (!step) return;
  const tabs = [...event.currentTarget.querySelectorAll('[role="tab"]')], at = tabs.indexOf(document.activeElement);
  if (at < 0) return;
  event.preventDefault();
  const next = tabs[(at + step + tabs.length) % tabs.length];
  next.focus(); next.click();
}

/** E5: a labeled button that opens a menu ("Add ⌄", "Index ⌄", "New ⌄"). */
export function MenuButton({ label, icon = null, items = [], primary = false, disabled = false, className = "" }) {
  return <Menu.Root>
    <Menu.Trigger className={"menu-button" + (primary ? " is-primary" : "") + (className ? " " + className : "")} disabled={disabled}>
      {icon}<span>{label}</span><ChevronDown size={14} aria-hidden="true" />
    </Menu.Trigger>
    <Menu.Portal><Menu.Positioner side="bottom" align="start" sideOffset={6} collisionPadding={8} className="action-menu-positioner">
      <Menu.Popup className="action-menu-popup" aria-label={label}>
        {items.filter(Boolean).map(({ id, label: text, Icon, disabled: off, run, hint }) =>
          <Menu.Item key={id} disabled={!!off} onClick={run}>{Icon && <Icon size={16} aria-hidden="true" />}<span>{text}</span>{hint && <small className="menu-hint">{hint}</small>}</Menu.Item>)}
      </Menu.Popup>
    </Menu.Positioner></Menu.Portal>
  </Menu.Root>;
}
import { Check, ChevronDown, ChevronUp } from "lucide-react";

// Render the popup in the document, rather than delegating its colors and
// geometry to Qt's platform-native <select> popup.
export function ThemedSelect({
  label,
  name,
  value,
  options,
  onChange,
  disabled = false,
  className = "",
  itemStyle = null,
}) {
  const selected = options.find(([key]) => String(key) === String(value));
  return (
    <Select.Root
      name={name}
      value={value}
      disabled={disabled}
      items={options.map(([key, text]) => ({ value: key, label: text }))}
      onValueChange={(next) => {
        if (next !== null) onChange?.(next);
      }}
    >
      <Select.Trigger
        className={`themed-select-trigger ${className}`}
        aria-label={label}
      >
        <Select.Value>
          {selected?.[1] ??
            (value ? `Unavailable: ${value}` : "Choose an option")}
        </Select.Value>
        <Select.Icon>
          <ChevronDown size={15} aria-hidden="true" />
        </Select.Icon>
      </Select.Trigger>
      <Select.Portal>
        <Select.Positioner
          className="themed-select-positioner"
          sideOffset={5}
          alignItemWithTrigger={false}
        >
          <Select.Popup className="themed-select-popup">
            <Select.ScrollUpArrow className="themed-select-scroll-arrow">
              <ChevronUp size={14} />
            </Select.ScrollUpArrow>
            <Select.List className="themed-select-list">
              {options.map(([key, text, unavailable = false]) => (
                <Select.Item
                  className="themed-select-item"
                  key={String(key)}
                  value={key}
                  disabled={unavailable}
                  style={itemStyle?.(key) || undefined}
                >
                  <Select.ItemText>{text}</Select.ItemText>
                  <Select.ItemIndicator>
                    <Check size={14} aria-hidden="true" />
                  </Select.ItemIndicator>
                </Select.Item>
              ))}
            </Select.List>
            <Select.ScrollDownArrow className="themed-select-scroll-arrow">
              <ChevronDown size={14} />
            </Select.ScrollDownArrow>
          </Select.Popup>
        </Select.Positioner>
      </Select.Portal>
    </Select.Root>
  );
}

// Migration adapter preserves existing form event contracts without native popups.
export function SelectField({
  children,
  value,
  onChange,
  name,
  disabled,
  className = "",
  id,
  ...rest
}) {
  const generated = useId();
  const flatten = (nodes) =>
    Children.toArray(nodes).flatMap((node) => {
      if (!isValidElement(node)) return [];
      if (node.type === "option")
        return [
          [
            String(node.props.value ?? node.props.children),
            node.props.children,
            !!node.props.disabled,
          ],
        ];
      return flatten(node.props.children);
    });
  const options = flatten(children);
  return (
    <span className="select-field" id={id || generated} title={rest.title}>
      <ThemedSelect
        label={rest["aria-label"] || name || "Choose an option"}
        name={name}
        value={String(value ?? "")}
        options={options}
        disabled={disabled}
        className={className}
        onChange={(next) =>
          onChange?.({
            target: { name, value: next },
            currentTarget: { name, value: next },
          })
        }
      />
    </span>
  );
}

/** E5: advanced settings stay collapsed unless Developer details is on or the user opens them. */
export function SettingsDisclosure({ title, hint = "", children }) {
  const [open, setOpen] = useState(() => readUI("developer", false) === true);
  return <section className={"settings-disclosure" + (open ? " is-open" : "")}>
    <button type="button" className="settings-disclosure-toggle" aria-expanded={open} onClick={() => setOpen(v => !v)}>
      <span><strong>{title}</strong>{hint && <small>{hint}</small>}</span><ChevronDown size={16} aria-hidden="true" />
    </button>
    {open && <div className="settings-disclosure-body">{children}</div>}
  </section>;
}
