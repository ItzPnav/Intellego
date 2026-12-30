-- Intellego Neovim Companion (Loopback-only: 127.0.0.1)
local M = {}

M.config = {
  host = "127.0.0.1",
  port = 8000,
}

function M.setup(opts)
  opts = opts or {}
  -- Enforce loopback-only hard guardrail
  M.config.host = "127.0.0.1"
  if type(opts.port) == "number" and opts.port > 0 and opts.port <= 65535 then
    M.config.port = opts.port
  end

  vim.api.nvim_create_user_command("IntellegoStatus", function()
    M.request("GET", "/workspace/status", nil)
  end, {})

  vim.api.nvim_create_user_command("IntellegoSymbols", function(args)
    local raw = args.args or ""
    local encoded = raw:gsub("([^%w%-_%.~])", function(c)
      return string.format("%%%02X", string.byte(c))
    end)
    local q = (#encoded > 0) and ("?query=" .. encoded) or ""
    M.request("GET", "/workspace/symbols" .. q, nil)
  end, { nargs = "?" })

  vim.api.nvim_create_user_command("IntellegoSecurityScan", function()
    M.request("POST", "/security/scan", "{}")
  end, {})
end

function M.request(method, path, body)
  local url = string.format("http://%s:%d%s", M.config.host, M.config.port, path)
  local cmd = { "curl", "-sS", "-X", method, "-H", "Content-Type: application/json" }
  if body then
    table.insert(cmd, "-d")
    table.insert(cmd, body)
  end
  table.insert(cmd, url)

  local out = vim.fn.system(cmd)
  vim.notify("[Intellego] " .. out, vim.log.levels.INFO)
  return out
end

return M
