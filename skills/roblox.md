# Roblox Luau (Studio, RemoteEvents, DataStore, UI)
- Server is authoritative: validate type, range, distance and rate of every RemoteEvent argument.
- DataStore calls go in pcall with retry; use UpdateAsync; never overwrite data after a failed load.
- Save on PlayerRemoving and BindToClose.
- UI lives in client LocalScripts; use Scale sizing and test on a phone screen size.
- Check create.roblox.com docs with web_fetch for any API you are not sure of.
- You edit files only. You cannot see or run Roblox Studio, so ask the user to test there.
