"""Open a Session Manager shell or an SSH ProxyCommand to a stack hostname."""
import argparse
import os
import socket
import subprocess


def instance_id(host):
    ip = socket.gethostbyname(host)
    result = subprocess.check_output([
        "aws", "ec2", "describe-instances", "--filters",
        f"Name=ip-address,Values={ip}", "Name=instance-state-name,Values=running",
        "--query", "Reservations[].Instances[].InstanceId", "--output", "text",
    ], text=True)
    ids = result.split()
    if len(ids) != 1 or not ids[0].startswith("i-"):
        raise ValueError(f"Expected exactly one running EC2 instance for {ip}")
    return ids[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host")
    parser.add_argument("--ssh", type=int, metavar="PORT")
    args = parser.parse_args()
    command = ["aws", "ssm", "start-session", "--target", instance_id(args.host)]
    if args.ssh is not None:
        if not 1 <= args.ssh <= 65535:
            parser.error("Invalid SSH port")
        command.extend(["--document-name", "AWS-StartSSHSession",
                        "--parameters", f"portNumber={args.ssh}"])
    os.execvp("aws", command)


if __name__ == "__main__":
    main()
