import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { App } from "./App";
import { FakeApiClient, idleStatus } from "./test/fakes";

describe("App", () => {
  it("shows the index statistics on load", async () => {
    render(<App api={new FakeApiClient()} />);
    expect(await screen.findByText(/python 20, go 22/)).toBeInTheDocument();
    expect(screen.getByText(/native chunker/)).toBeInTheDocument();
  });

  it("searches and renders highlighted results with source line numbers", async () => {
    const api = new FakeApiClient();
    render(<App api={api} />);

    await userEvent.type(screen.getByLabelText("Search query"), "volume discount");
    await userEvent.selectOptions(screen.getByLabelText("Language"), "python");
    await userEvent.click(screen.getByRole("button", { name: "Search" }));

    expect(await screen.findByText("1 results in 3.5 ms")).toBeInTheDocument();
    expect(api.searches).toEqual([{ query: "volume discount", limit: 10, language: "python", path_prefix: undefined }]);
    expect(screen.getByText("volume_discount", { selector: "code.symbol" })).toBeInTheDocument();
    expect(screen.getByText("0.812")).toBeInTheDocument();

    const code = screen.getByTestId("code-block");
    expect(code).toHaveTextContent("def volume_discount");
    expect(code.querySelectorAll(".line-number")[0]).toHaveTextContent("8");
    expect(code.querySelectorAll(".token").length).toBeGreaterThan(3);
  });

  it("does not search for a blank query", async () => {
    const api = new FakeApiClient();
    render(<App api={api} />);
    await screen.findByText(/python 20/);
    expect(screen.getByRole("button", { name: "Search" })).toBeDisabled();
    expect(api.searches).toHaveLength(0);
  });

  it("re-indexes and reports the result", async () => {
    const api = new FakeApiClient();
    api.statuses = [
      idleStatus,
      {
        ...idleStatus,
        state: "succeeded",
        total_files: 8,
        processed_files: 8,
        report: {
          files_scanned: 8,
          files_added: 1,
          files_modified: 2,
          files_deleted: 0,
          files_unchanged: 5,
          files_failed: 0,
          chunks_embedded: 4,
          chunks_reused: 9,
          chunks_removed: 1,
          seconds: 0.42,
          errors: [],
        },
      },
    ];
    render(<App api={api} />);
    await screen.findByText(/python 20/);

    await userEvent.click(screen.getByRole("button", { name: "Re-index" }));
    expect(await screen.findByText(/Indexing 1\/8 files/)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText(/Indexed in 0.42s/)).toBeInTheDocument(), { timeout: 3000 });
  });
});
