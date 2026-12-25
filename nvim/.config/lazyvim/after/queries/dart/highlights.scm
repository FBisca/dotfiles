; extends

; VS Code colours these as operators.
[
  ":"
  "?"
  "=>"
  "?."
] @operator

; The name in `object.method(...)` and `const Type.named(...)`.
((selector
  [
    (unconditional_assignable_selector (identifier) @function.method.call)
    (conditional_assignable_selector (identifier) @function.method.call)
  ])
  .
  (selector
    (argument_part)))

(const_object_expression
  (type_identifier)
  .
  (identifier) @function.method.call)
