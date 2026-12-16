/** General advice per backend rule. The tools report findings without a fix. */
export const RULES: Record<string, { label: string; advice: string }> = {
  long_function: { label: "Long function", advice: "Split it along its natural steps and name each one. Keep the original as a short outline." },
  high_complexity: { label: "High complexity", advice: "Return early, extract branches into functions, or replace condition chains with a lookup." },
  duplicate_function_body_candidate: { label: "Possible duplicate", advice: "Compare the copies. If they should always change together, keep one and import it." },
  dynamic_code_execution: { label: "Dynamic code execution", advice: "Replace eval or exec with a parser or an explicit table of allowed operations." },
  dynamic_code_execution_fixture: { label: "Code example in a string", advice: "Informational. Confirm the string is a test fixture and is never executed." },
  safe_literal_parser_usage: { label: "Literal parsing", advice: "Informational. ast.literal_eval doesn't run code; limit input size if it is untrusted." },
  unsafe_deserialization: { label: "Unsafe deserialization", advice: "Use a safe loader or a data-only format such as JSON for anything you did not write yourself." },
  subprocess_shell_enabled: { label: "Shell-enabled subprocess", advice: "Pass an argument list with shell=False. If a shell is unavoidable, never build the command from input." },
  subprocess_dynamic_command: { label: "Dynamic subprocess command", advice: "Check where the arguments come from and allow only known values." },
  subprocess_literal_argv: { label: "Fixed subprocess command", advice: "Informational. The command is a literal argument list." },
  possible_sql_string_concatenation: { label: "SQL built from strings", advice: "Use bound parameters instead of formatting values into the query." },
  possible_hardcoded_secret: { label: "Possible hardcoded secret", advice: "If it is real, revoke it, load it from the environment, and remove it from history." },
};

export const ruleLabel = (rule: string) => RULES[rule]?.label ?? rule.replace(/_/g, " ");
