# Storage system

The storage system supports two types of storage, "local" and "API". There is
a common interface to both types of storage so that they can be interchanged
as necessary (for development and debugging).

"Local storage" means a file store and a database. This is used by the API
server and by the management and development CLI tools.

"API storage" means storage that retrieves all data from the Concord API
server. This is used by the toolkit and the worker process.


## Storage API

All storage endpoints work with `DataProduct` values, i.e., any internal
representations used for storage purposes are not exposed to users.

**QUESTION: What is the relationship between, for example, the NetCDF advected
trajetories "data product" and the aviation tiles "data product"? They're
really different representations of the same data, but they're produced by
different workflows (necessarily, because of the staged approach to
advection).**


## Local storage

### Initialization

A local store needs both a file store (passed as a single root directory) and
a database connection. The database connection should probably be specified as
a SQLAlchemy URL of the form
`dialect[+driver]://user:password@host/dbname[?key=value..]` or, possibly
better, as the components of the connection string: dialect and driver are
fixed (Postgres and probably `psycopg2`).


## API storage
