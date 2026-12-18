import { navigate } from "../../lib/router";
import { useWorkspace } from "../../state/workspace";

/** Opens a new chat with a question ready to edit. Nothing is sent until the person sends it. */
export function useAskAbout() {
  const { openConversation, setDraft } = useWorkspace();
  return (path: string, question = `Explain what \`${path}\` does and how it is used.`) => {
    openConversation(null);
    setDraft({ text: question, files: [path] });
    navigate("workspace");
  };
}
